
import pathlib

FILES = {}

FILES['backend/app/services/feishu_gateway.py'] = open('feishu_gateway_template.txt', 'r').read() if False else ''
FILES['backend/app/services/feishu_event_handler.py'] = ''
FILES['backend/app/api/feishu.py'] = ''

for path, content in FILES.items():
    p = pathlib.Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(content, encoding='utf-8')
    print(f'Written: {path}')
