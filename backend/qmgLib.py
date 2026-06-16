#!/usr/bin/env python
# Sample code for ARM of Unicorn. Nguyen Anh Quynh <aquynh@gmail.com>
# Python sample ported by Loi Anh Tuan <loianhtuan@gmail.com>

from __future__ import print_function
import dynemu
import sys
import os
import gc
import io
import typing
import struct
from PIL import Image 

def qmLoadLibrary():
    mu = dynemu.Dynemu()
    mu.memory_map(0x0, 512*1024) # Code
    mu.memory_map(0x02000000, 64*1024*1024) # Buffer
    
    mu.memory_map(0x08000000, 2*1024*1024) # Memstub
    mu.memory_map(0xa0000000, 64*1024*1024) # Dynmem
    
    mu.memory_map(0xfe000000, 2*1024*1024) # Stack Pointer
    mu.write_bytes(0x0, open(os.path.join(os.path.dirname(__file__), "libQmageDecoder_s3.so"), "rb").read())
    
    mu.upload_memstub(0x08000000, 0xa0000000, 0x4000000)
    mu.set_reg(dynemu.Regs.R0, 0)
    mu.set_reg(dynemu.Regs.SP, 0xfe040000)
    
    mu.execute(0x08000000)
    
    mu.write_u32(0x270f4, 0x08000004) # Malloc
    mu.write_u32(0x270f0, 0x08000008) # Memcpy
    mu.write_u32(0x27128, 0x0800000c) # Free
    mu.write_u32(0x27114, 0x08000010) # Memset
    mu.write_u32(0x270fc, 0x08000014) # Calloc
    mu.write_u32(0x27108, 0x08000018) # Realloc
    mu.write_u32(0x270ec, 0x0800001c) # Memmove
    
    return mu

def qmDecodeFrame(data, length, old_tables=False):
    mu = qmLoadLibrary()
   
    if old_tables:
        mu.write_bytes(0x30924, bytes(mu.read_bytes(0x2f918, 0x800)))
   
    mu.write_bytes(0x02000000, bytes(data))

    # 01 - To initialize
    out_offset = 0x02000000 + len(data) + 0x10000

    mu.set_reg(dynemu.Regs.R0, 0x02000000)        
    mu.set_reg(dynemu.Regs.R1, len(data))
    mu.set_reg(dynemu.Regs.R2, out_offset)

    mu.set_reg(dynemu.Regs.SP, 0xfe040000)            

    # 02 - Decode
    mu.execute(0x1b09)  

    temp = mu.read_bytes(out_offset, length)    
    
    del mu

    return temp

class BootSamsungQMG():
    def __init__(self, file, old_tables=False):
        self.__parsed = False
        header = open(file, "rb").read(0x20)
        assert header[:0x2] in [b"QM", b"IM"] , "Not a valid QMG format"
        self.width, self.height = struct.unpack("<HH", header[0x2:0x6] if header[:0x2] == b"IM" else header[0x6:0xa])
        self.frames = struct.unpack("<H", header[0xa:0xc] if header[:0x2] == b"IM" else header[0x10:0x12])[0]

        self._bppType = header[3]

        if header[:2] == b"IM":
            self._bppType = 0
            
            if header[7] in [0x5a, 0x5b]:
                if (header[6] >> 6) & 1:
                    self._bppType = 6

            elif header[7] in [0x5c, 0x5d]:
                if (header[6] >> 6) & 1:
                    self._bppType = 6            

                elif (header[8] >> 6) & 1:
                    self._bppType = 3         
                    
            else:
                raise Exception("Unknown version type")

        self._parsed = True

        qmgData = open(file, "rb").read()

        self._mu = qmLoadLibrary()

        if old_tables:
            self._mu.write_bytes(0x30924, bytes(self._mu.mem_read(0x2f918, 0x800)))

        self._mu.write_bytes(0x02000000, qmgData)    
        
        # 01 - To Initialize
        self._out_offset = 0x02000000 + len(qmgData) + 0x10000

        self._mu.set_reg(dynemu.Regs.R0, 0x02000000)        
        self._mu.set_reg(dynemu.Regs.R1, 1)
        self._mu.set_reg(dynemu.Regs.R2, len(qmgData))

        self._mu.set_reg(dynemu.Regs.SP, 0xfe040000)            

        # 02 - Decode
        self._aniPtr = self._mu.execute(0x19fd)
        #print(self._mu.reg_read(dynemu.Regs.R0))

        assert self._aniPtr, "QMG initialize failed" 

        self._curFrame = 0   

    def get(self):
        if self._curFrame >= self.frames:
            return None

        self._curFrame += 1
        
        self._mu.set_reg(dynemu.Regs.R0, self._aniPtr)
        self._mu.set_reg(dynemu.Regs.R1, self._out_offset)

        #self._mu.mem_write(self._out_offset, b"\xff"*((self.width*self.height)*4))

        ret = self._mu.execute(0x1aa5)         
        #print(f"decode ret: {ret}")
        
        data = self._mu.read_bytes(self._out_offset, (self.width*self.height)*4)

        def splitAlphaRGB5658(data):
            alpha = []
            pixels = []

            offset = 0
            while offset<len(data):
                pixels.append(data[offset:offset+2])
                alpha.append(data[offset+2])
                offset += 3

            return pixels, alpha
        
        def splitAlphaRGB8565(data):
            alpha = []
            pixels = []

            offset = 0
            while offset<len(data):
                alpha.append(data[offset])
                pixels.append(data[offset+1:offset+3])                
                offset += 3

            return pixels, alpha

        if self._bppType == 0:
            return Image.frombytes("RGB", (self.width, self.height), bytes(data), "raw", "BGR;16", 0, 1)
        
        elif self._bppType == 1:
            return Image.frombytes("RGB", (self.width, self.height), bytes(data))
        
        elif self._bppType == 2:
            return Image.frombytes("RGB", (self.width, self.height), bytes(data), "raw", "BGR", 0, 1)
        
        elif self._bppType == 3:
            pixData, pixAlph = splitAlphaRGB5658(data[:self.width*self.height*3])
            temp = Image.frombytes("RGB", (self.width, self.height), b"".join(pixData), "raw", "BGR;16", 0, 1).convert("RGBA")
            temp.putalpha(Image.frombytes("L", (self.width, self.height), bytes(pixAlph)))

            return temp

        elif self._bppType == 4:
            pixData, pixAlph = splitAlphaRGB8565(data[:self.width*self.height*3])
            temp = Image.frombytes("RGB", (self.width, self.height), b"".join(pixData), "raw", "BGR;16", 0, 1).convert("RGBA")
            temp.putalpha(Image.frombytes("L", (self.width, self.height), bytes(pixAlph)))

            return temp

        elif self._bppType == 5:
            return Image.frombytes("RGBA", (self.width, self.height), bytes(data), "raw", "ARGB", 0, 1)
        
        elif self._bppType == 6:
            return Image.frombytes("RGBA", (self.width, self.height), bytes(data))
        
        elif self._bppType == 7:
            return Image.frombytes("RGBA", (self.width, self.height), bytes(data), "raw", "BGRA", 0, 1)
        
        else:
            raise Exception(f"unknown bpp type: {self._bppType}")

    def __iter__(self):
        return self

    def __next__(self):
        frame = self.get()
        if not frame: raise StopIteration()
        return frame
                
    def __del__(self):
        if self.__parsed:
            del self._mu
            del self._heap
            gc.collect()    

def ifgDecode(file: typing.Union[io.RawIOBase, bytearray, bytes, str], old_tables=False):
    dataIn = None
    if isinstance(file, bytes) or isinstance(file, bytearray):        
        dataIn = file
    elif isinstance(file, io.RawIOBase):
        dataIn = file.read()
    else:
        dataIn = open(file, "rb").read()

    header = dataIn[:0x18]
    assert header[:0x4] == b"IFEG" or header[:0x2] == b"IM" or header[:0x2] == b"QM", "Not a valid IFG file."    

    if header[:0x4] == b"IFEG":
        assert (header[0xb] & 0x15) == 0x15, "Not an iMaster IFG file."
        assert header[0x9] in [0, 1], "Invalid codec type."

        width, height = struct.unpack("<HH", header[4:8])
    
        data = qmDecodeFrame(dataIn, (width*height*4), old_tables)
        def splitAlphaRGB5658(data):
            alpha = []
            pixels = []

            offset = 0
            while offset<len(data):
                pixels.append(data[offset:offset+2])
                alpha.append(data[offset+2])
                offset += 3

            return pixels, alpha

        if header[0x10] == 0x0:
            if header[0x8] == 0x1:
                return Image.frombytes("RGB", (width, height), data, "raw", "BGR;16", 0, 1)
            elif header[0x8] == 0x2:
                return Image.frombytes("RGB", (width, height), data)
            elif header[0x8] == 0x3:
                return Image.frombytes("RGBA", (width, height), data)
            else:
                return Image.frombytes("RGB", (width, height), data, "raw", "BGR;16", 0, 1)
        else:
            pixData, pixAlph = splitAlphaRGB5658(data[:width*height*3])
            temp = Image.frombytes("RGB", (width, height), b"".join(pixData), "raw", "BGR;16", 0, 1).convert("RGBA")
            temp.putalpha(Image.frombytes("L", (width, height), bytes(pixAlph)))

            return temp        
        
    elif header[:0x2] == b"IM":
        width, height, flags, version = struct.unpack("<HHBB", header[2:8])

        outFormat = 0
        if version in [0x5a, 0x5b]:
            if (flags >> 6) & 1:
                outFormat = 1

        elif version in [0x5c, 0x5d]:
            if (flags >> 6) & 1:
                outFormat = 1            

            elif (header[8] >> 6) & 1:
                outFormat = 2         
                   
        else:
            raise Exception("Unknown version type")
        
        def splitAlphaRGB5658(data):
            alpha = []
            pixels = []

            offset = 0
            while offset<len(data):
                pixels.append(data[offset:offset+2])
                alpha.append(data[offset+2])
                offset += 3

            return pixels, alpha
        
        data = qmDecodeFrame(dataIn, (width*height*4), old_tables)
            
        if outFormat == 0:
            return Image.frombytes("RGB", (width, height), data, "raw", "BGR;16", 0, 1)
        elif outFormat == 1:
            return Image.frombytes("RGBA", (width, height), data)
        else:
            pixData, pixAlph = splitAlphaRGB5658(data[:width*height*3])
            temp = Image.frombytes("RGB", (width, height), b"".join(pixData), "raw", "BGR;16", 0, 1).convert("RGBA")
            temp.putalpha(Image.frombytes("L", (width, height), bytes(pixAlph)))

            return temp
            
    elif header[:0x2] == b"QM":
        width, height = struct.unpack("<HH", header[6:10])
        def splitAlphaRGB5658(data):
            alpha = []
            pixels = []

            offset = 0
            while offset<len(data):
                pixels.append(data[offset:offset+2])
                alpha.append(data[offset+2])
                offset += 3

            return pixels, alpha
        
        def splitAlphaRGB8565(data):
            alpha = []
            pixels = []

            offset = 0
            while offset<len(data):
                alpha.append(data[offset])
                pixels.append(data[offset+1:offset+3])                
                offset += 3

            return pixels, alpha
        
        data = qmDecodeFrame(dataIn, (width*height*4), old_tables)

        if header[3] == 0:
            return Image.frombytes("RGB", (width, height), bytes(data), "raw", "BGR;16", 0, 1)
        
        elif header[3] == 1:
            return Image.frombytes("RGB", (width, height), bytes(data))
        
        elif header[3] == 2:
            return Image.frombytes("RGB", (width, height), bytes(data), "raw", "BGR", 0, 1)
        
        elif header[3] == 3:
            pixData, pixAlph = splitAlphaRGB5658(data[:width*height*3])
            temp = Image.frombytes("RGB", (width, height), b"".join(pixData), "raw", "BGR;16", 0, 1).convert("RGBA")
            temp.putalpha(Image.frombytes("L", (width, height), bytes(pixAlph)))

            return temp
        
        elif header[3] == 4:
            pixData, pixAlph = splitAlphaRGB8565(data[:width*height*3])
            temp = Image.frombytes("RGB", (width, height), b"".join(pixData), "raw", "BGR;16", 0, 1).convert("RGBA")
            temp.putalpha(Image.frombytes("L", (width, height), bytes(pixAlph)))

            return temp
        
        elif header[3] == 5:
            return Image.frombytes("RGBA", (width, height), bytes(data), "raw", "ARGB", 0, 1)
        
        elif header[3] == 6:
            return Image.frombytes("RGBA", (width, height), bytes(data))
        
        elif header[3] == 7:
            return Image.frombytes("RGBA", (width, height), bytes(data), "raw", "BGRA", 0, 1)

if __name__ == "__main__":
    import sys
    ifgDecode(sys.argv[1]).save(sys.argv[2])            
