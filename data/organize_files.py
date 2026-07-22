"""去重、归类解压后的文件到 knowledge/。"""

import filecmp
import hashlib
import shutil
from pathlib import Path
from collections import defaultdict

PROJECT_ROOT = Path(__file__).parent.parent
TEMP_DIR = PROJECT_ROOT / "data" / "_extracted"
RAW_DIR = PROJECT_ROOT / "data" / "raw"
KNOWLEDGE_DIR = PROJECT_ROOT / "knowledge"


def file_hash(path: Path, chunk_size=8192) -> str:
    """计算文件 SHA256 哈希。"""
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while chunk := f.read(chunk_size):
            h.update(chunk)
    return h.hexdigest()


def is_supported(ext: str) -> bool:
    """支持的文件类型。"""
    return ext.lower() in (".txt", ".md", ".pdf", ".docx", ".doc")


def classify_path(path: Path) -> str | None:
    """根据文件路径和名称判断属于 knowledge/ 下哪个话题。

    返回话题文件夹名，如 "03-教务学业/奖助学金"
    """
    p_str = str(path)

    # 教学大纲 → 培养方案与课程
    if "教学大纲" in p_str or "课程大纲" in p_str:
        # 判断是哪个专业
        majors = {
            "计算机科学与技术": "计算机科学与技术",
            "智能科学与技术": "智能科学与技术",
            "软件工程": "软件工程",
            "网络工程": "网络工程中外合作",
        }
        for kw, major in majors.items():
            if kw in p_str:
                return f"06-培养方案与课程/{major}"
        return "06-培养方案与课程"

    # 奖助学金
    if any(kw in p_str for kw in ("奖助", "奖学金", "助学金")):
        return "03-教务学业/奖助学金"

    # 专业分流
    if "专业分流" in p_str:
        return "03-教务学业/专业分流"

    # 党团建设
    if any(kw in p_str for kw in ("党团", "团员", "推优")):
        return "03-教务学业/党团建设"

    # 社团管理
    if any(kw in p_str for kw in ("社团", "星级学生社团")):
        return "03-教务学业/社团管理"

    # 学生违纪/学籍管理
    if any(kw in p_str for kw in ("学籍", "违纪", "违规", "纪律")):
        return "03-教务学业/学籍管理"

    # 评优评先
    if any(kw in p_str for kw in ("评优", "评先")):
        return "03-教务学业/评优评先"

    # 第二课堂
    if "第二课堂" in p_str or "创新学分" in p_str or "创新创业" in p_str:
        return "03-教务学业/第二课堂与创新学分"

    # 社会实践
    if "社会实践" in p_str:
        return "03-教务学业/社会实践"

    # 综合测评
    if "综合测评" in p_str or "素质综合测评" in p_str:
        return "03-教务学业/综合测评"

    # 保研推免
    if any(kw in p_str for kw in ("保研", "推免")):
        return "03-教务学业/保研推免"

    # 学科竞赛
    if "竞赛" in p_str:
        return "03-教务学业/学科竞赛"

    # 心理健康
    if any(kw in p_str for kw in ("心理", "心灵通")):
        return "04-校园生活/心理健康"

    # 校园卡
    if any(kw in p_str for kw in ("一卡通", "校园卡")):
        return "04-校园生活/校园卡与一卡通"

    # 培养方案 PDF
    if "培养方案" in p_str or "教学计划" in p_str or "招生计划" in p_str:
        majors_map = {
            "计算机科学与技术": "计算机科学与技术",
            "智能科学与技术": "智能科学与技术",
            "软件工程": "软件工程",
            "网络工程": "网络工程中外合作",
            "产业计划": "软件工程产业计划",
        }
        for kw, major in majors_map.items():
            if kw in p_str:
                return f"06-培养方案与课程/{major}"
        return "06-培养方案与课程"

    # 学生学业/成长规划
    if "学业发展" in p_str or "学生成长" in p_str:
        return "06-培养方案与课程"

    # 实习
    if any(kw in p_str for kw in ("实习", "认识实习", "生产实习", "毕业实习")):
        return "06-培养方案与课程"

    # 教学质量国家标准（通用）
    if "教学质量" in p_str or "国家标准" in p_str:
        return "06-培养方案与课程"

    # 学生组织/干部
    if any(kw in p_str for kw in ("学生干部", "学生组织", "组织奖励")):
        return "03-教务学业/评优评先"

    # 推优/入党
    if any(kw in p_str for kw in ("推优", "入党")):
        return "03-教务学业/党团建设"

    # 家庭经济困难认定
    if "家庭经济困难" in p_str:
        return "03-教务学业/奖助学金"

    # 科技创新/竞赛
    if "科技竞赛" in p_str:
        return "03-教务学业/学科竞赛"

    # 学生手册
    if "学生手册" in p_str or "辅导猫" in p_str:
        return "04-校园生活/校园服务"

    # 学术/学习
    if any(kw in p_str for kw in ("学业", "选课", "学术")):
        return "03-教务学业/教务系统指南"

    # 论文/发表
    if any(kw in p_str for kw in ("论文发表", "投稿")):
        return "07-就业与发展/就业指南"

    # 体育/运动
    if any(kw in p_str for kw in ("体育", "运动")):
        return "04-校园生活/体育与场馆"

    # 毕业论文/设计
    if any(kw in p_str for kw in ("毕业设计", "毕业论文")):
        return "06-培养方案与课程"

    return None


def get_readable_name(path: Path) -> str:
    """从路径和文件名提取可读的文件名。"""
    return path.name


def collect_all_new_files() -> list[Path]:
    """收集临时目录和 raw 目录下所有新文件。"""
    files = []

    # 临时解压目录
    if TEMP_DIR.exists():
        for f in TEMP_DIR.rglob("*"):
            if f.is_file() and is_supported(f.suffix):
                files.append(f)

    # data/raw 下已有的散文件（部分已经解压但没进 knowledge）
    if RAW_DIR.exists():
        for f in RAW_DIR.rglob("*"):
            if f.is_file() and is_supported(f.suffix):
                # 跳过已经在 TEMP_DIR 里也存在的（避免重复）
                rel = f.relative_to(RAW_DIR)
                if not (TEMP_DIR / rel).exists():
                    files.append(f)

    return files


def organize():
    """去重并归类到 knowledge/。"""
    all_files = collect_all_new_files()
    print(f"待处理文件: {len(all_files)}")

    # 按内容哈希去重
    seen_hashes = set()
    unique_files = []

    for f in all_files:
        h = file_hash(f)
        if h not in seen_hashes:
            seen_hashes.add(h)
            unique_files.append(f)

    print(f"去重后: {len(unique_files)} 个唯一文件（去掉了 {len(all_files) - len(unique_files)} 个重复）")

    # 按话题分组
    by_topic = defaultdict(list)
    no_topic = []

    for f in unique_files:
        topic = classify_path(f)
        if topic:
            by_topic[topic].append(f)
        else:
            no_topic.append(f)

    print(f"\n=== 按话题分布 ===")
    for topic in sorted(by_topic.keys()):
        print(f"  {topic}: {len(by_topic[topic])} 个文件")

    if no_topic:
        print(f"\n未分类（需手动处理）: {len(no_topic)} 个文件")
        for f in no_topic[:20]:
            print(f"  └ {f}")

    # 复制到 knowledge/
    print(f"\n=== 开始复制到 knowledge/ ===")
    copied = 0
    for topic, files in sorted(by_topic.items()):
        target_dir = KNOWLEDGE_DIR / topic
        target_dir.mkdir(parents=True, exist_ok=True)

        for f in files:
            name = get_readable_name(f)
            target = target_dir / name

            # 跳过已存在的
            if target.exists():
                continue

            try:
                shutil.copy2(f, target)
                copied += 1
                print(f"  + {topic}/{name}")
            except Exception as e:
                print(f"  ❌ {name}: {e}")

    print(f"\n共复制 {copied} 个新文件到 knowledge/")


if __name__ == "__main__":
    organize()
