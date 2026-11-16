import struct, zlib

def make_png(size):
    def chunk(t, d):
        c = t + d
        return struct.pack('>I', len(d)) + c + struct.pack('>I', zlib.crc32(c) & 0xFFFFFFFF)
    
    header = b'\x89PNG\r\n\x1a\n'
    ihdr = chunk(b'IHDR', struct.pack('>IIBBBBB', size, size, 8, 2, 0, 0, 0))
    
    raw = b''
    for y in range(size):
        raw += b'\x00'
        for x in range(size):
            cx, cy = size//2, size//2
            r = size // 3
            d = (x-cx)**2 + (y-cy)**2
            if d < r*r:
                raw += b'\xff\xff\xff'
            elif d < (r+4)**2:
                raw += b'\x5d\x40\x37'
            else:
                raw += b'\xef\xeb\xe9'
    
    return header + ihdr + chunk(b'IDAT', zlib.compress(raw)) + chunk(b'IEND', b'')

with open('/opt/cafe-order-router/static/icon-192.png', 'wb') as f:
    f.write(make_png(192))
with open('/opt/cafe-order-router/static/icon-512.png', 'wb') as f:
    f.write(make_png(512))
print('Icons created')
