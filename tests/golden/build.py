import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
facts = [
    ("年假", "正式员工每年带薪年假十五天。"),
    ("病假", "每年全薪病假为六天。"),
    ("报销", "差旅报销必须提供合法有效发票。"),
    ("出差", "跨城出差需要提前两个工作日审批。"),
    ("加班", "工作日加班优先安排调休。"),
    ("试用期", "新员工试用期为三个月。"),
    ("离职", "正式员工离职需提前三十天通知。"),
    ("社保", "社保由公司与员工依法共同缴纳。"),
    ("工资", "工资每月十日发放。"),
    ("奖金", "年度奖金依据绩效评定发放。"),
    ("设备", "办公电脑遗失需当日上报。"),
    ("门禁", "门禁卡不得转借他人。"),
    ("保密", "客户资料不得上传公共网盘。"),
    ("备份", "项目文件每周执行一次备份。"),
    ("安全", "发现安全事件应在一小时内报告。"),
    ("会议", "项目例会每周一上午十点举行。"),
    ("验收", "项目验收需要客户书面确认。"),
    ("联系", "项目支持邮箱为support@example.com。"),
    ("部署", "生产部署必须执行双人复核。"),
    ("版本", "紧急修复版本需要补充回归测试。"),
]
unanswerable = [
    "公司班车几点发车？",
    "办公室乒乓球台在哪里？",
    "董事长私人电话是多少？",
    "公司明年股价是多少？",
    "食堂下周三菜单是什么？",
    "停车场月卡多少钱？",
    "公司是否提供宿舍？",
    "本周天气如何？",
    "总经理午餐吃什么？",
    "附近电影院票价是多少？",
]
cases = []
for index, (anchor, source) in enumerate(facts, start=1):
    cases.append(
        {
            "id": f"gold-{index:03d}",
            "question": f"{anchor}制度的具体规定是什么？",
            "answerable": True,
            "document": "golden-source.md",
            "heading_path": ["金标准", anchor],
            "source_text": source,
            "content_hash": hashlib.sha256(source.encode()).hexdigest(),
        }
    )
for index, question in enumerate(unanswerable, start=1):
    cases.append(
        {
            "id": f"gold-{20 + index:03d}",
            "question": question,
            "answerable": False,
            "document": "golden-source.md",
            "heading_path": [],
            "source_text": "",
            "content_hash": "",
        }
    )
(ROOT / "tests/golden/questions.json").write_text(
    json.dumps(cases, ensure_ascii=False, indent=2) + "\n"
)
(ROOT / "tests/fixtures/golden-source.md").write_text(
    "# 金标准\n\n"
    + "\n\n".join(
        f"## {anchor}\n\n{source}{'本条款用于明确执行口径与验收要求。' * 35}"
        for anchor, source in facts
    )
    + "\n"
)
print("generated 30 golden cases")
