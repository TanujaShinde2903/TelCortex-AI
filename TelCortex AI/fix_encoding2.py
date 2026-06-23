files = [
    r'C:\Users\Tanuja\Desktop\TelCortex AI\TelCortex AI\backend\app\services\retention_email_service.py',
    r'C:\Users\Tanuja\Desktop\TelCortex AI\TelCortex AI\frontend\src\components\dashboard\RetentionCampaignDashboard.tsx',
    r'C:\Users\Tanuja\Desktop\TelCortex AI\TelCortex AI\frontend\src\components\dashboard\ChurnIntelligence.tsx',
]

import os

for path in files:
    with open(path, 'rb') as f:
        data = f.read()
    # Replace all Windows-1252 special bytes with ASCII equivalents
    replacements = {
        0x96: ord('-'),   # en-dash
        0x97: ord('-'),   # em-dash
        0x91: ord("'"),   # left single quote
        0x92: ord("'"),   # right single quote
        0x93: ord('"'),   # left double quote
        0x94: ord('"'),   # right double quote
        0x85: ord('.'),   # ellipsis
        0x9d: ord('?'),   # unused
        0x9c: ord('o'),   # ligature
        0xa0: ord(' '),   # non-breaking space
    }
    fixed = bytearray()
    for b in data:
        if b in replacements:
            fixed.append(replacements[b])
        else:
            fixed.append(b)
    fixed_bytes = bytes(fixed)
    try:
        fixed_bytes.decode('utf-8')
        with open(path, 'wb') as f:
            f.write(fixed_bytes)
        print(f'Fixed: {os.path.basename(path)}')
    except UnicodeDecodeError as e:
        print(f'Still bad after fix ({os.path.basename(path)}): {e}')
        # Find remaining bad bytes
        bad = [(i, hex(b)) for i, b in enumerate(fixed_bytes) if b > 127]
        print(f'  Remaining non-ASCII: {bad[:10]}')
