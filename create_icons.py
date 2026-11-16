import struct
import zlib

def create_png(width, height, color):
    """Create a simple PNG icon"""
    def make_chunk(chunk_type, data):
        chunk = chunk_type + data
        return struct.pack('>I', len(data)) + chunk + struct.pack('>I', zlib.crc32(chunk) & 0xFFFFFFFF)

    header = b'\x89PNG\r\n\x1a\n'
    ihdr = make_chunk(b'IHDR', struct.pack('>IIBBBBB', width, height, 8, 2, 0, 0, 0))

    # Create pixel data
    raw_data = b''
    for y in range(height):
        raw_data += b'\x00'  # filter byte
        for x in range(width):
            # Simple coffee cup icon - brown square with white center
            cx, cy = width//2, height//2
            r = min(width, height) // 3
            dx, dy = x - cx, y - cy
            if dx*dx + dy*dy < r*r:
                raw_data += bytes([255, 255, 255])  # White center
            elif dx*dx + dy*dy < (r+5)*(r+5):
                raw_data += bytes(color)  # Brown border
            else:
                raw_data += bytes([239, 235, 233])  # Background

    compressed = zlib.compress(raw_data)
    idat = make_chunk(b'IDAT', compressed)
    iend = make_chunk(b'IEND', b'')

    return header + ihdr + idat + iend

# Create icons
brown = [93, 64, 55]  # #5D4037

png_192 = create_png(192, 192, brown)
png_512 = create_png(512, 512, brown)

with open('/opt/cafe-order-router/static/icon-192.png', 'wb') as f:
    f.write(png_192)

with open('/opt/cafe-order-router/static/icon-512.png', 'wb') as f:
    f.write(png_512)

print(f"Created icons: {len(png_192)} bytes, {len(png_512)} bytes")
