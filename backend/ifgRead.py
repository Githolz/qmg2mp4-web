import os
import sys
import numpy
import qmgLib

def main():
	if len(sys.argv) < 2:
		print("Not enough arguments")
		sys.exit(1)

	f = bytearray()
	i = open(sys.argv[1], "rb")
	
	g = i.read()
	print("Read file")
	while g != b"":
		f += g
		g = i.read()

	print("Done read")
	offset = f.find(b"QM")

	try:
		os.mkdir(sys.argv[1] + "_ext_ifg_cv")	
	except Exception:
		pass

	c = 0	
	while offset != -1:
		c += 1
		w = int(numpy.frombuffer(f[offset+6:offset+8], dtype=numpy.uint16)[0])
		h = int(numpy.frombuffer(f[offset+8:offset+10], dtype=numpy.uint16)[0])		
		type = int(numpy.frombuffer(f[offset+2:offset+4], dtype=numpy.uint16)[0])

		try:
			if w <= 320 and h <= 320 and type in [0xb, 0xc, 0xd, 0xe, 0xf]: 
				print(f"IFG! {w}, {h}")		
				fn = f"{sys.argv[1]}_ext_ifg_cv/IFG_{c}_{w}_{h}.png"
				qmgLib.ifgDecode(bytes(f[offset:offset+0x200000])).save(fn)
		except Exception as e:
			print("e:",e)
			pass

		offset = f.find(b"QM", offset+1)	

if __name__ == "__main__":
	main()
