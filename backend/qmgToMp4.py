import av
import qmgLib
import sys
import os

if __name__ == '__main__':
    inQmg = qmgLib.BootSamsungQMG(sys.argv[1])
    print("start decode")

    qmg_frames = [x for x in inQmg]
    avFormat = av.open(sys.argv[2], mode="w", format="mp4")
    
    print("converting to MP4")
    
    vStream = avFormat.add_stream("h264", rate=12)
    vStream.width = qmg_frames[0].width
    vStream.height = qmg_frames[0].height
    vStream.pix_fmt = "yuv420p"
    vStream.options = {"crf": "18"}
    
    for f in qmg_frames:
        frame = av.VideoFrame.from_bytes(f.convert("RGBA").tobytes(), f.width, f.height)
        for p in vStream.encode(frame):
            avFormat.mux(p)
            
    for p in vStream.encode():
        avFormat.mux(p)
        
    print("Done")
    avFormat.close()