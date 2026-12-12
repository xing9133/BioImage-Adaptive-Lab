"""Shared gesture setup for binary-mask correction dialogs."""
from PySide6.QtGui import QShortcut,QKeySequence
from PySide6.QtWidgets import QPushButton,QMessageBox

def install_mask_tools(dialog,layout,on_change):
    pane=dialog.corrected
    finish=QPushButton("完成多边形");cancel=QPushButton("取消选区")
    finish.setEnabled(False);cancel.setEnabled(False)
    layout.addWidget(finish);layout.addWidget(cancel)
    def pending(n):
        finish.setEnabled(pane.gesture_mode=="polygon" and n>=3)
        cancel.setEnabled(n>0)
    def configure(*args):
        mode=dialog.mode.currentData()
        pane.set_edit_mode(mode!="pan")
        gesture="polygon" if mode in ("poly_add","poly_erase") else "stroke" if mode in ("paint","erase") else "click"
        pane.configure_gesture(gesture,dialog.radius.value(),mode in ("paint","poly_add"))
        pending(0)
    def apply(points):
        mode=dialog.mode.currentData()
        if mode not in ("paint","erase","poly_add","poly_erase"):return
        try:
            if dialog.session.paint_path(points,dialog.radius.value(),mode in ("paint","poly_add"),mode.startswith("poly_")):
                on_change()
        except Exception as e:QMessageBox.warning(dialog,"区域精修",str(e))
    def undo():
        if pane.gesture:pane.cancel_gesture()
        else:dialog.undo_action()
    pane.gestureChanged.connect(pending);pane.gestureFinished.connect(apply)
    finish.clicked.connect(pane.finish_gesture);cancel.clicked.connect(pane.cancel_gesture)
    dialog.mode.currentIndexChanged.connect(configure);dialog.radius.valueChanged.connect(configure)
    dialog._undo_shortcut=QShortcut(QKeySequence.Undo,dialog);dialog._undo_shortcut.activated.connect(undo)
    dialog._finish_shortcut=QShortcut(QKeySequence("Ctrl+Return"),dialog)
    dialog._finish_shortcut.activated.connect(lambda:pane.finish_gesture() if pane.gesture_mode=="polygon" else None)
    configure()
