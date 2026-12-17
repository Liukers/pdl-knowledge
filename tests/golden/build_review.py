import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
FACTS = [
    ("入职登记", "新员工入职当天需要完成什么手续？", "新员工入职当日完成账号开通。"),
    ("合同续签", "固定期限合同到期前多久评估续签？", "固定期限合同到期前三十日评估续签。"),
    ("转正评估", "试用期员工的转正评估在什么时候完成？", "试用期结束前五个工作日完成转正评估。"),
    ("标准工时", "标准工作日的上下班时间如何安排？", "标准工作日工作时间为九点至十八点。"),
    ("午休时间", "公司规定的午休时段是什么？", "工作日午休为十二点至十三点。"),
    ("远程办公", "申请远程办公需要提前多久？", "远程办公需提前一个工作日申请。"),
    ("外勤登记", "外勤人员什么时候登记客户拜访记录？", "外勤人员应在当天登记客户拜访记录。"),
    ("安全培训", "新员工必须在什么期限内完成信息安全培训？", "新员工首月必须完成信息安全培训。"),
    ("密码传递", "是否可以在公共聊天群发送账号密码？", "账号密码不得通过公共聊天群发送。"),
    ("终端归还", "员工离职时办公终端何时归还？", "离职当日归还全部办公终端。"),
    ("数据分级", "客户合同应标记为什么资料级别？", "客户合同统一标记为内部机密资料。"),
    ("文件命名", "项目归档文件的名称需要包含哪些信息？", "项目归档文件应包含日期和版本号。"),
    ("代码评审", "生产代码合并前需要怎样的评审？", "生产代码合并前必须通过至少一名同事评审。"),
    ("变更窗口", "生产变更通常安排在什么时间？", "生产变更统一安排在工作日二十点后。"),
    ("故障值班", "重大故障值班人员需要多久响应？", "重大故障值班人员需在十分钟内响应。"),
    ("故障复盘", "重大故障应在多长时间内完成复盘？", "重大故障应在两个工作日内完成复盘。"),
    ("采购审批", "超过五千元的采购需要谁审批？", "单笔超过五千元的采购需要总经理审批。"),
    ("付款核对", "向供应商付款前需要核对哪些材料？", "供应商付款前应完成合同和验收单核对。"),
    ("发票主体", "增值税发票抬头应与什么保持一致？", "增值税发票抬头必须与签约主体一致。"),
    ("合同盖章", "合同盖章前必须完成哪项审核？", "合同盖章前必须完成法务审核。"),
]
UNANSWERABLE = [
    "办公楼电梯维保人员的联系电话是多少？",
    "前台今天收到了多少件快递？",
    "董事长明天的午餐吃什么？",
    "公司下一季度的股价是多少？",
    "附近健身房年卡多少钱？",
    "公司茶水间今天供应哪种咖啡？",
    "总经理的私人车牌号是什么？",
    "员工宿舍今晚的无线网络密码是什么？",
    "客户昨天晚上的聚餐地点在哪里？",
    "明天公司门口的快递柜还有几个空位？",
]


def main():
    cases = []
    for index, (anchor, question, source_text) in enumerate(FACTS, start=1):
        cases.append(
            {
                "id": f"review-{index:03d}",
                "question": question,
                "answerable": True,
                "document": "review-source.md",
                "heading_path": ["独立复核", anchor],
                "source_text": source_text,
                "content_hash": hashlib.sha256(source_text.encode()).hexdigest(),
            }
        )
    for index, question in enumerate(UNANSWERABLE, start=21):
        cases.append(
            {
                "id": f"review-{index:03d}",
                "question": question,
                "answerable": False,
                "document": "review-source.md",
                "heading_path": [],
                "source_text": "",
                "content_hash": "",
            }
        )
    (ROOT / "tests/golden/review.json").write_text(
        json.dumps(cases, ensure_ascii=False, indent=2) + "\n"
    )
    (ROOT / "tests/fixtures/review-source.md").write_text(
        "# 独立复核\n\n"
        + "\n\n".join(
            f"## {anchor}\n\n{source_text}{'本条款仅用于独立复核集的稳定来源绑定。' * 35}"
            for anchor, _, source_text in FACTS
        )
        + "\n"
    )
    print("generated independent review set: 20 answerable + 10 unanswerable")


if __name__ == "__main__":
    main()
