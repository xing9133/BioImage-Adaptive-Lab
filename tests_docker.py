"""Real Docker integration; only synthetic input. Run in a disposable Linux CI VM."""
import numpy as np
from external_protocol import request,decode_result
from external_runner import backend,execute

def main():
    prefix,image=backend()
    a=np.zeros((16,16,3),np.uint8);a[2:6,2:6,0]=255
    source="import numpy as np\ndef analyze(image, params):\n    m=(image[:,:,0]>100).astype(np.uint8)*255\n    return {'summary':{'area':int((m>0).sum())},'objects':[],'mask':m}\n"
    raw=execute(prefix,image,request(a,source,{}))
    s,_,m=decode_result(raw,a.shape,{"area":"px2"})
    assert s["area"]==16 and int((m>0).sum())==16
    # Probe from inside disposable CI container, bypassing static review only for tests.
    probe="import os,socket,numpy as np\ndef analyze(image, params):\n    assert os.getuid()==65532\n    assert not os.path.exists('/var/run/docker.sock')\n    try:\n        open('/opt/bioimage/test-write','w')\n    except OSError: pass\n    else: raise RuntimeError('writable root')\n    try:\n        socket.create_connection(('1.1.1.1',443),timeout=1)\n    except OSError: pass\n    else: raise RuntimeError('network accessible')\n    return {'summary':{'area':0},'objects':[],'mask':np.zeros(image.shape[:2],np.uint8)}\n"
    decode_result(execute(prefix,image,request(a,probe,{})),a.shape,{"area":"px2"})
    try:execute(prefix,image,request(a,"def analyze(image, params):\n    while True: pass\n",{}),timeout=5)
    except TimeoutError:pass
    else:raise AssertionError("timeout not enforced")
    print("Docker synthetic analysis, non-root, read-only root, no socket/network, timeout: passed")
if __name__=="__main__":main()
