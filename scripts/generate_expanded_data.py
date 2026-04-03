"""
生成扩展的示例数据（500条结算记录）
覆盖更多拒付场景
"""

import csv
import random
from datetime import datetime, timedelta
from pathlib import Path

# 诊断编码及其相关科室
DIAGNOSIS_CODES = {
    "内分泌科": [
        ("E11.5", "2型糖尿病伴有眼并发症"),
        ("E11.6", "2型糖尿病伴有其他特指并发症"),
        ("E11.9", "2型糖尿病不伴并发症"),
        ("E13.9", "其他特指糖尿病不伴并发症"),
        ("E14.5", "未特指糖尿病伴有眼并发症"),
        ("E10-E14", "糖尿病类目范围"),
        ("I10", "原发性高血压"),
        ("I25.1", "动脉粥样硬化性心脏病"),
    ],
    "心内科": [
        ("I25.1", "动脉粥样硬化性心脏病"),
        ("I48.9", "心房颤动"),
        ("I50.0", "充血性心力衰竭"),
        ("I11.0", "高血压性心脏病"),
        ("I63.9", "脑梗死"),
        ("I10", "原发性高血压"),
    ],
    "神经内科": [
        ("I63.9", "脑梗死"),
        ("G40.9", "癫痫"),
        ("R56.0", "癫痫大发作"),
        ("I10", "原发性高血压"),
        ("G43.9", "偏头痛"),
        ("R51", "头痛"),
    ],
    "呼吸内科": [
        ("J18.9", "肺炎"),
        ("J45.9", "哮喘"),
        ("J44.001", "慢性阻塞性肺疾病急性加重"),
        ("J44.101", "慢性支气管炎"),
        ("R50.9", "发热"),
    ],
    "肾内科": [
        ("N18.9", "慢性肾病"),
        ("N19", "肾功能衰竭"),
        ("I12.9", "高血压性肾病"),
        ("E11.9", "2型糖尿病"),
    ],
    "消化内科": [
        ("K29.5", "慢性胃炎"),
        ("K30", "消化不良"),
        ("K21.0", "胃食管反流病"),
        ("K76.0", "脂肪肝"),
        ("K70.3", "酒精性肝病"),
    ],
    "骨科": [
        ("M54.5", "腰痛"),
        ("M25.5", "关节痛"),
        ("M17.9", "膝关节病"),
        ("M15.9", "多关节炎"),
        ("M81.9", "骨质疏松"),
        ("M80.9", "病理性骨折"),
        ("M51.2", "椎间盘疾患"),
    ],
    "普外科": [
        ("K35.9", "急性阑尾炎"),
        ("K40.9", "腹股沟疝"),
        ("K40.4", "绞窄性腹股沟疝"),
    ],
    "肝胆外科": [
        ("K80.2", "胆囊结石伴有急性胆囊炎"),
        ("K81.0", "急性胆囊炎"),
    ],
    "感染科": [
        ("J18.9", "肺炎"),
        ("R50.9", "发热"),
    ],
}

# 手术操作编码
SURGERY_CODES = {
    "普外科": [("47.0100", "阑尾切除术"), ("53.1000", "腹股沟疝修补术")],
    "骨科": [("03.9200", "脊柱手术"), ("80.8500", "膝关节置换术")],
    "心内科": [("36.1200", "冠状动脉支架置入术"), ("36.1500", "经皮冠状动脉介入治疗")],
    "肾内科": [("38.1200", "血液透析用血管通路建立")],
    "肝胆外科": [("51.2200", "腹腔镜胆囊切除术")],
}

# 计费项目编码（药品、诊疗项目）
BILLING_ITEMS = {
    # 药品
    "C10AA01": ("辛伐他汀", "调脂药"),
    "C10AB01": ("非诺贝特", "调脂药"),
    "A10BH01": ("西格列汀", "降糖药"),
    "A10BA02": ("二甲双胍", "降糖药"),
    "A10BD02": ("二甲双胍/格列美脲", "降糖药复方"),
    "B01AC04": ("氯吡格雷", "抗血小板药"),
    "B01AE01": ("肝素", "抗凝药"),
    "N02BE01": ("对乙酰氨基酚", "解热镇痛药"),
    "N02AJ01": ("曲马多", "镇痛药"),
    "N02CJ01": ("托烷司琼", "止吐药"),
    "R03AC02": ("沙丁胺醇", "支气管舒张剂"),
    "R03AK03": ("布地奈德/福莫特罗", "吸入糖皮质激素"),
    "A02BC01": ("奥美拉唑", "质子泵抑制剂"),
    "A02BC02": ("泮托拉唑", "质子泵抑制剂"),
    "A11HA04": ("维生素B6", "维生素类"),
    "A11HA02": ("维生素B1", "维生素类"),
    "A11HA01": ("维生素A", "维生素类"),
    "H02AA02": ("氢化可的松", "糖皮质激素"),
    "J01DB01": ("头孢氨苄", "抗生素"),
    "J01DD01": ("头孢曲松", "抗生素"),
    "M01AB01": ("吲哚美辛", "非甾体抗炎药"),
    "M02AX01": ("辣椒辣素外用", "局部镇痛药"),
    "M05BA04": ("阿仑膦酸钠", "骨质疏松治疗药"),
    "C01BD01": ("胺碘酮", "抗心律失常药"),
    "C03CA01": ("呋塞米", "利尿剂"),
    "N03AF01": ("卡马西平", "抗癫痫药"),
    "R05.AB.01": ("氨溴索", "祛痰药"),
}

# 科室常用计费项目组合
DEPARTMENT_BILLING_PATTERNS = {
    "内分泌科": ["A10BH01", "C10AA01", "N02BE01", "A11HA02"],
    "心内科": ["B01AC04", "C10AA01", "N02BE01", "A11HA02", "C01BD01", "C03CA01"],
    "神经内科": ["N03AF01", "N02BE01", "A11HA01", "B01AE01"],
    "呼吸内科": ["R03AC02", "R03AK03", "N02BE01", "R05.AB.01", "J01DD01"],
    "肾内科": ["C10AA01", "A10BA02", "B01AE01", "N02BE01"],
    "消化内科": ["A02BC01", "N02BE01", "A11HA04"],
    "骨科": ["N02AJ01", "M02AX01", "A11HA01", "M01AB01", "M05BA04"],
    "普外科": ["H02AA02", "J01DB01", "N02BE01", "A11HA04"],
    "肝胆外科": ["A02BC02", "N02BE01", "A11HA04"],
    "感染科": ["J01DD01", "N02BE01", "R05.AB.01"],
}

# 拒付原因定义
DENIAL_REASONS = {
    "D001": ("诊断与手术操作不匹配", 0.15),
    "D002": ("计费项目与诊断不相关", 0.12),
    "D003": ("药品用量超出说明书范围", 0.18),
    "D004": ("诊疗项目重复计费", 0.10),
    "D005": ("手术操作与主诊断不符", 0.12),
    "D006": ("限制性药品无用药依据", 0.15),
    "D007": ("检查项目过度组合", 0.08),
    "D008": ("住院天数超出合理范围", 0.14),
    "D009": ("中医适宜技术滥用", 0.06),
    "D010": ("一次性耗材重复计费", 0.05),
    "D011": ("诊断编码选择错误", 0.10),
    "D012": ("手术等级与收费标准不匹配", 0.08),
    "D013": ("药品适应症不符", 0.16),
    "D014": ("未完成必须完成的诊疗项目", 0.12),
    "D015": ("会诊记录缺失", 0.07),
}

INSURANCE_TYPES = ["城镇职工基本医疗保险", "城乡居民基本医疗保险"]

# 科室权重（用于随机选择）
DEPARTMENTS = list(DIAGNOSIS_CODES.keys())

def generate_date(start_date, end_date):
    """生成随机日期"""
    start = datetime.strptime(start_date, "%Y-%m-%d")
    end = datetime.strptime(end_date, "%Y-%m-%d")
    delta = end - start
    random_days = random.randint(0, delta.days)
    return (start + timedelta(days=random_days)).strftime("%Y-%m-%d")

def generate_amount(department, item_count):
    """根据科室和项目数量生成金额"""
    base_amount = random.uniform(1000, 20000)
    department_multiplier = {
        "心内科": 1.5, "神经内科": 1.3, "肾内科": 1.4,
        "骨科": 1.2, "普外科": 1.1, "肝胆外科": 1.2,
        "内分泌科": 0.9, "呼吸内科": 1.0, "消化内科": 1.0,
        "感染科": 1.0
    }.get(department, 1.0)
    return round(base_amount * department_multiplier * (item_count / 20), 2)

def should_deny(diagnosis, surgery, billing_items, department, total_amount, item_count, stay_days):
    """判断是否应该拒付"""
    denial_reasons = []

    # 规则1：诊断与手术不匹配
    if surgery and diagnosis not in ["K35.9", "K40.9", "K40.4", "M54.5", "M25.5", "M17.9", "M15.9", "N18.9", "I25.1", "I63.9"]:
        if random.random() < 0.3:
            denial_reasons.append("D001")

    # 规则2：计费项目与诊断不相关
    expected_items = DEPARTMENT_BILLING_PATTERNS.get(department, [])
    irrelevant_count = len(set(billing_items) - set(expected_items[:3]))
    if irrelevant_count > 2 and random.random() < 0.25:
        denial_reasons.append("D002")

    # 规则3：药品用量异常（项目数量过多）
    if item_count > 30 and random.random() < 0.3:
        denial_reasons.append("D003")

    # 规则4：重复计费（同时有多个相似项目）
    if len(billing_items) > 5 and random.random() < 0.2:
        denial_reasons.append("D004")

    # 规则5：手术与诊断不符
    surgery_depts = {"普外科", "骨科", "心内科", "肾内科", "肝胆外科"}
    if surgery and department not in surgery_depts and random.random() < 0.25:
        denial_reasons.append("D005")

    # 规则6：限制性药品
    restricted_items = ["B01AE01", "C01BD01", "N03AF01"]
    if any(item in restricted_items for item in billing_items) and random.random() < 0.25:
        denial_reasons.append("D006")

    # 规则7：检查过度组合
    if len(billing_items) > 6 and random.random() < 0.2:
        denial_reasons.append("D007")

    # 规则8：住院天数异常
    if stay_days > 14 and total_amount < 5000 and random.random() < 0.25:
        denial_reasons.append("D008")

    # 规则9：药品适应症不符
    if any(item.startswith("A10") for item in billing_items):
        if diagnosis not in ["E11.5", "E11.6", "E11.9", "E13.9", "E14.5"] and random.random() < 0.3:
            denial_reasons.append("D013")

    # 规则10：诊断编码错误
    if diagnosis.startswith("E") and department not in ["内分泌科"] and random.random() < 0.2:
        denial_reasons.append("D011")

    # 规则11：手术等级不匹配
    if surgery:
        surgery_amount = total_amount * 0.4
        if surgery_amount < 2000 and random.random() < 0.2:
            denial_reasons.append("D012")

    # 规则12：未完成必要项目
    if item_count < 10 and total_amount > 5000 and random.random() < 0.2:
        denial_reasons.append("D014")

    # 规则13：会诊记录缺失
    if stay_days > 7 and random.random() < 0.15:
        denial_reasons.append("D015")

    return denial_reasons

def generate_record(case_num, start_date="2024-01-01", end_date="2024-09-30"):
    """生成单条记录"""
    case_id = f"C{case_num:03d}"

    # 选择科室和诊断
    department = random.choice(DEPARTMENTS)
    diag_codes = DIAGNOSIS_CODES[department]
    diagnosis = random.choice(diag_codes)[0]

    # 手术操作
    surgery = ""
    if department in SURGERY_CODES and random.random() < 0.4:
        surgery_tuple = random.choice(SURGERY_CODES[department])
        surgery = f"['{surgery_tuple[0]}']"
    else:
        surgery = "[]"

    # 计费项目
    base_items = DEPARTMENT_BILLING_PATTERNS.get(department, ["N02BE01"])
    billing_items = random.sample(base_items, min(random.randint(3, 6), len(base_items)))
    # 添加一些随机项目
    extra_items = random.sample(list(BILLING_ITEMS.keys())[:10], random.randint(0, 2))
    billing_items = list(set(billing_items + extra_items))

    # 生成日期
    admission_date = generate_date(start_date, end_date)
    admission_dt = datetime.strptime(admission_date, "%Y-%m-%d")
    stay_days = random.randint(3, 20)
    discharge_date = (admission_dt + timedelta(days=stay_days)).strftime("%Y-%m-%d")

    # 金额和项目数
    item_count = len(billing_items) + random.randint(5, 20)
    total_amount = generate_amount(department, item_count)

    # 拒付判断
    denial_reason_codes = should_deny(diagnosis, surgery, billing_items, department, total_amount, item_count, stay_days)

    if denial_reason_codes:
        denial_flag = 1
        denial_reasons_str = "['" + "', '".join(denial_reason_codes) + "']"
    else:
        denial_flag = 0
        denial_reasons_str = "[]"

    # 保险类型
    insurance_type = random.choice(INSURANCE_TYPES)

    # 医生ID（关联科室）
    doctor_id = f"D{random.randint(1, 100):03d}"

    return {
        "case_id": case_id,
        "diagnosis_codes": f"['{diagnosis}']",
        "surgery_codes": surgery,
        "billing_items": "['" + "', '".join(billing_items) + "']",
        "total_amount": total_amount,
        "item_count": item_count,
        "denial_flag": denial_flag,
        "denial_reason_codes": denial_reasons_str,
        "department": department,
        "doctor_id": doctor_id,
        "admission_date": admission_date,
        "discharge_date": discharge_date,
        "insurance_type": insurance_type,
    }

def main():
    """生成500条记录"""
    # 首先读取已有的100条记录
    existing_records = []
    existing_path = Path(__file__).parent.parent / "data" / "sample_claims.csv"
    if existing_path.exists():
        with open(existing_path, "r", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            for row in reader:
                existing_records.append(row)
        print(f"读取了 {len(existing_records)} 条已有记录")

    # 生成新的400条记录
    new_records = []
    for i in range(101, 501):
        record = generate_record(i)
        new_records.append(record)

    # 合并
    all_records = existing_records + new_records
    print(f"总计 {len(all_records)} 条记录")

    # 写入CSV
    fieldnames = [
        "case_id", "diagnosis_codes", "surgery_codes", "billing_items",
        "total_amount", "item_count", "denial_flag", "denial_reason_codes",
        "department", "doctor_id", "admission_date", "discharge_date", "insurance_type"
    ]

    with open(existing_path, "w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(all_records)

    print(f"已写入 {len(all_records)} 条记录到 {existing_path}")

    # 统计信息
    denial_count = sum(1 for r in all_records if int(r["denial_flag"]) == 1)
    print(f"拒付率: {denial_count}/{len(all_records)} = {denial_count/len(all_records):.1%}")

    # 按科室统计
    dept_stats = {}
    for r in all_records:
        dept = r["department"]
        if dept not in dept_stats:
            dept_stats[dept] = {"total": 0, "denied": 0}
        dept_stats[dept]["total"] += 1
        dept_stats[dept]["denied"] += int(r["denial_flag"])

    print("\n科室拒付统计:")
    for dept, stats in sorted(dept_stats.items()):
        rate = stats["denied"] / stats["total"] * 100 if stats["total"] > 0 else 0
        print(f"  {dept}: {stats['denied']}/{stats['total']} ({rate:.1f}%)")

if __name__ == "__main__":
    main()