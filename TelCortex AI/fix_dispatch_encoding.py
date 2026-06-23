import os

files = [
    r'C:\Users\Tanuja\Desktop\TelCortex AI\TelCortex AI\backend\app\services\dispatch_service.py',
    r'C:\Users\Tanuja\Desktop\TelCortex AI\TelCortex AI\backend\app\routes\dispatch.py',
    r'C:\Users\Tanuja\Desktop\TelCortex AI\TelCortex AI\backend\app\models\field_dispatch.py',
]

replacements = {
    0x96: ord('-'),
    0x97: ord('-'),
    0x91: ord("'"),
    0x92: ord("'"),
    0x93: ord('"'),
    0x94: ord('"'),
    0x85: ord('.'),
    0xa0: ord(' '),
}

for path in files:
    with open(path, 'rb') as f:
        data = f.read()
    fixed = bytes([replacements.get(b, b) for b in data])
    try:
        fixed.decode('utf-8')
        with open(path, 'wb') as f:
            f.write(fixed)
        print(f'OK: {os.path.basename(path)}')
    except UnicodeDecodeError as e:
        print(f'Still bad {os.path.basename(path)}: {e}')
        bad = [(i, hex(b)) for i, b in enumerate(fixed) if b > 127]
        print(f'  Bad bytes: {bad[:5]}')
