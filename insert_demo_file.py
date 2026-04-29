import sys
import os
sys.path.append(os.path.join(os.getcwd(), "backend"))

from sqlmodel import Session, create_engine, select
from app.models.knowledge import KnowledgeItem
from app.core.config import settings
import datetime

engine = create_engine(settings.DATABASE_URL)

def insert_file():
    with Session(engine) as session:
        # Check if exists
        existing = session.exec(select(KnowledgeItem).where(KnowledgeItem.title == "场地移交单（样例）")).first()
        if existing:
            print("File already exists.")
            return

        item = KnowledgeItem(
            title="场地移交单（样例）",
            category="Template",
            content_summary="标准的施工现场场地移交单模板，包含移交内容、双方签字栏及注意事项。",
            file_path="manual_entry_placeholder", 
            tags="场地移交,模板,施工准备",
            upload_date=datetime.datetime.now(),
            parsed_content="""
# 场地移交单

**项目名称**：____________________
**移交编号**：____________________
**日期**：____年__月__日

## 一、移交范围
1. 红线内场地（详见附图）
2. 场内现有设施：
   - [ ] 围挡
   - [ ] 临时道路
   - [ ] 水电接驳点
   - [ ] 其他：__________

## 二、现状描述
1. 场地标高：__________
2. 地下管线情况：
   - [ ] 已探明并标识
   - [ ] 未探明
3. 地面障碍物：
   - [ ] 已清除
   - [ ] 待清除（详见清单）

## 三、移交确认
**移交方（盖章）**：__________
代表签字：__________
日期：__________

**接收方（盖章）**：__________
代表签字：__________
日期：__________

## 四、备注
1. 本单据一式四份，移交方、接收方、监理方、建设方各执一份。
2. 签署后，场地安全管理责任即刻转移至接收方。
""",
            project_id=None, # General file
            is_manual=False,
            source="File"
        )
        session.add(item)
        session.commit()
        print("Inserted '场地移交单（样例）'")

if __name__ == "__main__":
    insert_file()
