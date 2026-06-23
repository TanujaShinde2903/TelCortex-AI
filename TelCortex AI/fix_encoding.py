import os

files = [
    r'C:\Users\Tanuja\Desktop\TelCortex AI\TelCortex AI\frontend\src\app\retention\page.tsx',
    r'C:\Users\Tanuja\Desktop\TelCortex AI\TelCortex AI\frontend\src\lib\retention-campaign-types.ts',
    r'C:\Users\Tanuja\Desktop\TelCortex AI\TelCortex AI\frontend\src\components\dashboard\RetentionCampaignDashboard.tsx',
    r'C:\Users\Tanuja\Desktop\TelCortex AI\TelCortex AI\frontend\src\components\dashboard\ChurnIntelligence.tsx',
    r'C:\Users\Tanuja\Desktop\TelCortex AI\TelCortex AI\frontend\src\components\layout\Sidebar.tsx',
]

all_ok = True
for path in files:
    with open(path, 'rb') as f:
        data = f.read()
    try:
        data.decode('utf-8')
        print(f'OK: {os.path.basename(path)}')
    except UnicodeDecodeError as e:
        print(f'BAD: {os.path.basename(path)} -> {e}')
        all_ok = False

print()
print('All files clean!' if all_ok else 'Some files still have encoding issues.')
