#!/bin/sh
echo "https://dl-cdn.alpinelinux.org/alpine/latest-stable/main" > /etc/apk/repositories
apk update && apk add python3
wget http://192.168.100.128:8000/client.py
wget http://192.168.100.128:8000/protocol.py
mkdir -p test_files
python3 -c "import os,struct,zlib; open('test_files/notes.txt','w').write('CS1330 Network Project Test\n'*360); open('test_files/sample_doc.pdf','wb').write(b'%PDF-1.4\n'+b'%'*524280+b'\n%%EOF\n'); c=lambda t,d:struct.pack('>I',len(d))+t+d+struct.pack('>I',zlib.crc32(t+d)&0xffffffff); raw=b''.join(b'\x00'+bytes([((x+y)%256) for x in range(3600)]) for y in range(1200)); open('test_files/photo.png','wb').write(b'\x89PNG\r\n\x1a\n'+c(b'IHDR',struct.pack('>IIBBBBB',1200,1200,8,2,0,0,0))+c(b'IDAT',zlib.compress(raw,0))+c(b'IEND',b''))"
cp test_files/* .
echo "Done! Run: python3 client.py --host 192.168.100.128 --port 5000"
