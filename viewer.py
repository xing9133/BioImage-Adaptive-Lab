"""Display-only synchronized microscopy viewer. Never alters measured pixels."""
import numpy as np
from PySide6.QtCore import Qt, QRectF, QPointF, Signal
from PySide6.QtGui import QImage, QPainter, QColor, QPen, QPainterPath
from PySide6.QtWidgets import QWidget
from PIL import Image

CHANNELS = {"RGB": (1,1,1), "R": (1,0,0), "G": (0,1,0), "B": (0,0,1),
            "RG": (1,1,0), "RB": (1,0,1), "GB": (0,1,1)}

def channel_view(a, channel):
    if channel not in CHANNELS: raise ValueError("Unsupported channel")
    return np.ascontiguousarray(a * np.asarray(CHANNELS[channel], dtype=np.uint8))

def compose_mask(a, mask, kind, opacity):
    if not 0<=opacity<=1: raise ValueError("Opacity must be within 0..1")
    if mask.shape[:2]!=a.shape[:2]: raise ValueError("Mask dimensions do not match")
    out=a.copy()
    if kind=="nc":
        if mask.ndim!=3 or mask.shape[2]!=3: raise ValueError("Invalid N/C mask")
        regions=[(mask[:,:,0]>0,(0,230,255)),(mask[:,:,1]>0,(255,210,40))]
    else:
        if mask.ndim!=2: raise ValueError("Invalid binary mask")
        regions=[(mask>0,(40,230,130))]
    for selected,color in regions:
        # LUT is mathematically identical to the prior float expression, but avoids
        # allocating an N x 3 floating-point temporary for every opacity update.
        values=np.arange(256,dtype=np.float64)
        for ch,c in enumerate(color):
            lut=np.rint(values*(1-opacity)+c*opacity).astype(np.uint8)
            plane=out[:,:,ch];plane[selected]=lut[plane[selected]]
    return out

def qimage(a):
    a=np.ascontiguousarray(a)
    h,w,_=a.shape
    return QImage(a.data,w,h,3*w,QImage.Format_RGB888).copy()

class ImagePane(QWidget):
    cameraChanged=Signal(float,float,float)
    pixelClicked=Signal(int,int)
    gestureFinished=Signal(object)
    gestureChanged=Signal(int)
    def __init__(self,parent=None):
        super().__init__(parent)
        self.setMinimumSize(150,180)
        self.setMouseTracking(True)
        self.image=None; self.message="请选择图片"
        self.zoom=1.; self.cx=.5; self.cy=.5; self.drag=None; self.edit_mode=False
        self.gesture_mode='click';self.gesture=[];self.gesture_radius=5;self.gesture_positive=True;self.gesture_active=False
        self.setCursor(Qt.OpenHandCursor)

    def set_image(self,a=None,message="尚未分析"):
        self.image=qimage(a) if a is not None else None
        self.message=message; self.update()

    def set_qimage(self,image,message="尚未分析"):
        # QImage implicit sharing is safe: rendering never modifies its pixels.
        self.image=QImage(image) if image is not None else None
        self.message=message;self.update()

    def set_camera(self,zoom,cx,cy):
        self.zoom=max(1.,min(20.,float(zoom)))
        self.cx=max(0.,min(1.,float(cx))) if self.zoom>1 else .5
        self.cy=max(0.,min(1.,float(cy))) if self.zoom>1 else .5
        self.update()

    def change_camera(self,z,x,y):
        self.set_camera(z,x,y); self.cameraChanged.emit(self.zoom,self.cx,self.cy)

    def fit(self): self.change_camera(1.,.5,.5)

    def scale(self):
        if self.image is None: return 1.
        return min(max(1,self.width()-12)/self.image.width(),max(1,self.height()-12)/self.image.height())*self.zoom

    def target(self):
        s=self.scale(); w=self.image.width()*s; h=self.image.height()*s
        return QRectF(self.width()/2-self.cx*w,self.height()/2-self.cy*h,w,h)

    def paintEvent(self,event):
        p=QPainter(self); p.fillRect(self.rect(),QColor("#142333"))
        if self.image is None:
            p.setPen(QColor("#bfcedb")); p.drawText(self.rect(),Qt.AlignCenter,self.message)
        else:
            p.setRenderHint(QPainter.SmoothPixmapTransform,self.zoom<=2)
            p.drawImage(self.target(),self.image)
            self.draw_gesture(p)
        p.end()

    def draw_gesture(self,p):
        if not self.gesture:return
        rect=self.target();s=self.scale()
        points=[QPointF(rect.left()+(x+.5)*s,rect.top()+(y+.5)*s) for x,y in self.gesture]
        color=QColor(60,240,160,180) if self.gesture_positive else QColor(255,100,100,180)
        if self.gesture_mode=="stroke":
            pen=QPen(color,max(1.,self.gesture_radius*2*s),Qt.SolidLine,Qt.RoundCap,Qt.RoundJoin)
        else:pen=QPen(color,2,Qt.DashLine)
        p.setPen(pen)
        if len(points)==1:p.drawPoint(points[0])
        else:
            path=QPainterPath(points[0])
            for pt in points[1:]:path.lineTo(pt)
            if self.gesture_mode=="polygon" and len(points)>2:path.closeSubpath()
            p.drawPath(path)
    def cancel_gesture(self):
        self.gesture=[];self.gesture_active=False;self.gestureChanged.emit(0);self.update()
    def configure_gesture(self,mode,radius=5,positive=True):
        if mode not in ("click","stroke","polygon"):raise ValueError("未知编辑模式")
        self.cancel_gesture();self.gesture_mode=mode;self.gesture_radius=int(radius);self.gesture_positive=bool(positive)
    def finish_gesture(self):
        if self.gesture_mode=="polygon" and len(set(self.gesture))<3:return False
        if not self.gesture:return False
        pts=list(self.gesture);self.cancel_gesture();self.gestureFinished.emit(pts);return True
    def append_gesture(self,pixel):
        if len(self.gesture)>=10000:
            self.cancel_gesture();return False
        if not self.gesture or pixel!=self.gesture[-1]:
            self.gesture.append(pixel);self.gestureChanged.emit(len(self.gesture));self.update()
        return True

    def wheelEvent(self,event):
        if self.image is None: return
        z=max(1.,min(20.,self.zoom*(1.2**(event.angleDelta().y()/120))))
        old=self.target(); pos=event.position()
        if old.width()<=0 or old.height()<=0:return
        x=(pos.x()-old.left())/old.width(); y=(pos.y()-old.top())/old.height()
        w=old.width()*z/self.zoom; h=old.height()*z/self.zoom
        self.change_camera(z,x-(pos.x()-self.width()/2)/w,y-(pos.y()-self.height()/2)/h)
        event.accept()

    def image_pixel(self,pos):
        if self.image is None:return None
        rect=self.target()
        x=int((pos.x()-rect.left())/rect.width()*self.image.width())
        y=int((pos.y()-rect.top())/rect.height()*self.image.height())
        if not rect.contains(pos) or not(0<=x<self.image.width() and 0<=y<self.image.height()):return None
        return x,y

    def set_edit_mode(self,enabled):
        self.cancel_gesture();self.edit_mode=bool(enabled);self.drag=None
        self.setCursor(Qt.CrossCursor if self.edit_mode else Qt.OpenHandCursor)

    def mousePressEvent(self,event):
        if self.edit_mode and event.button()==Qt.LeftButton:
            pixel=self.image_pixel(event.position())
            if pixel is not None:
                if self.gesture_mode=='stroke':
                    self.cancel_gesture();self.gesture_active=True;self.append_gesture(pixel)
                elif self.gesture_mode=='polygon':self.append_gesture(pixel)
                else:self.pixelClicked.emit(*pixel)
            event.accept();return
        if self.image is not None and event.button()==Qt.LeftButton:
            self.drag=event.position(); self.setCursor(Qt.ClosedHandCursor); event.accept()
    def mouseMoveEvent(self,event):
        if self.edit_mode and self.gesture_active:
            pixel=self.image_pixel(event.position())
            if pixel is None or not(event.buttons()&Qt.LeftButton):self.cancel_gesture()
            else:self.append_gesture(pixel)
            event.accept();return
        if self.drag is None or self.image is None:return
        diff=event.position()-self.drag; self.drag=event.position()
        rect=self.target()
        self.change_camera(self.zoom,self.cx-diff.x()/rect.width(),self.cy-diff.y()/rect.height())
        event.accept()
    def mouseReleaseEvent(self,event):
        if self.edit_mode and self.gesture_active and event.button()==Qt.LeftButton:
            pixel=self.image_pixel(event.position())
            if pixel is None:self.cancel_gesture()
            elif self.append_gesture(pixel):self.finish_gesture()
        self.drag=None; self.setCursor(Qt.CrossCursor if self.edit_mode else Qt.OpenHandCursor); event.accept()
    def mouseDoubleClickEvent(self,event):
        if not self.edit_mode:self.fit()
        event.accept()

def read_mask(path):
    with Image.open(path) as im:
        return np.asarray(im).copy()
