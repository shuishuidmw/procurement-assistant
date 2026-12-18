"""采购需求的逐轮确认。已确认的表单和消息一起存储，可在刷新后继续。"""
import re

QUESTIONS = {
    "room_size": "您希望采购哪类设备？",
    "meeting_capacity": "这间会议室通常有多少人同时使用？",
    "meeting_usage": "这间会议室主要用于哪种活动？",
    "usage": "这些设备主要用于什么场景？",
    "equipment_types": "采购清单里需要包含哪些设备？",
    "capacity": "这批设备最需要满足哪项规格？",
    "budget": "这次采购的总预算是多少？",
    "rooms_count": "这次计划采购多少台或多少套？",
    "meeting_rooms": "这次需要为几间会议室配备设备？",
    "special": "还有其他特殊需求吗？",
}
CHOICES = {
    "room_size": ["办公设备", "教学设备", "实验设备", "IT设备", "会议设备"],
    "meeting_capacity": ["小型（10人及以下）", "中型（11–20人）", "大型（21人及以上）"],
    "meeting_usage": ["本地投屏演示", "远程视频会议", "培训讲座", "多种用途"],
    "meeting_rooms": ["1间", "2间", "3间", "数量待定"],
    "equipment_types": ["按用途推荐"],
    "capacity": ["按用途推荐", "需兼容现有设备"],
    "usage": ["日常办公", "教学培训", "科研实验", "用途待定"],
    "rooms_count": ["1套", "2套", "数量待定"],
    "budget": ["1万元以内", "1–3万元", "3–5万元", "总预算待定"],
    "special": ["没有其他特殊需求", "需要上门安装", "需要三年上门售后"],
}
ALIASES = {"meeting_capacity": "capacity", "meeting_usage": "usage", "meeting_rooms": "rooms_count"}
FIELDS = {ALIASES.get(k, k) for k in QUESTIONS}
BROAD = set(CHOICES["room_size"] + ["其他设备", "会议室设备", "办公用品"])
EQUIPMENT = re.compile(r"办公笔记本|笔记本电脑|笔记本|台式电脑|工作站|显示器|打印机|复印机|投影仪|会议平板|麦克风|话筒|摄像头|音箱|投屏器|显微镜|离心机|服务器|交换机|白板")
MONEY = re.compile(r"(?:单台|每台|每间|单间|每套|单套|总)?(?:预算)?\s*(?:不超过|约|最多)?\s*(?<![-\d.])(?:\d+(?:,\d{3})*(?:\.\d+)?\s*(?:万|千|元)?\s*[-–—~～至到]\s*)?\d+(?:,\d{3})*(?:\.\d+)?\s*(?:万元?|千元?|元)(?:以内|以下|以上|左右)?")
QUANTITY = re.compile(r"(?<![\d.\-负])([1-9]\d*|[一二两三四五六七八九十]+)\s*(间|套|台|件|个|部|块|支|张)")
NONE = re.compile(r"^(?:没(?:有)?|无|没有其他特殊需求|没有其他要求|无特殊要求|没有了|无其他需求|不用了|暂无|没有其他特殊要求)[。！! ]*$")
UNDECIDED = re.compile(r"待定|不确定|不知道|不清楚|按用途推荐|你推荐|您推荐|你决定|请推荐")
GENERATE = re.compile(r"(?:生成|直接给|出一份|重新整理|调整)(?:.{0,18})(?:方案|清单)|^生成三档方案$")
FINAL = "special"


def known(value):
    return bool(value) and value not in ("未知", "待确认", "未提供", "未明确")


def question_key(message):
    key = message.get("ask")
    if isinstance(key, str) and key in QUESTIONS:
        return key
    text = str(message.get("content", "")).strip()
    if text == "交付或使用方面有什么特别要求？":
        return FINAL
    return next((k for k, q in QUESTIONS.items() if text.endswith(q)), None)


def meeting(profile):
    return bool(re.search(r"会议室|会议设备|会议系统", str(profile.get("room_size", ""))))


def next_field(profile):
    sequence = (["room_size", "meeting_capacity", "meeting_usage", "equipment_types", "budget", "meeting_rooms"]
                if meeting(profile) else ["room_size", "equipment_types", "usage", "capacity", "rooms_count", "budget"])
    for field in sequence:
        value = profile.get(ALIASES.get(field, field))
        if not known(value) or (field == "equipment_types" and isinstance(value, list) and all(v in BROAD for v in value)):
            return field
    return FINAL


def ask(field, profile, prefix=""):
    options = CHOICES[field][:]
    if field == "equipment_types":
        if meeting(profile):
            options = ["显示与投屏", "音视频会议系统", "按用途推荐"]
        elif profile.get("room_size") == "办公设备":
            options = ["办公笔记本", "显示器", "打印机", "按用途推荐"]
    elif field == "rooms_count" and EQUIPMENT.search(str(profile.get("equipment_types", ""))):
        options = ["1台", "5台", "20台", "数量待定"]
    elif field == FINAL and known(profile.get("special")):
        prefix += "已记下「" + str(profile["special"]) + "」。"
    return prefix + QUESTIONS[field], {"ask": field, "profile": profile, "quick_replies": options, "plan": None}


def merge_special(old, new):
    if NONE.fullmatch(new):
        return old if known(old) else "无特殊要求"
    if not known(old) or NONE.fullmatch(str(old)) or new in str(old):
        return new if not known(old) or NONE.fullmatch(str(old)) else old
    return str(old) + "；" + new


def local_facts(text, field, profile):
    facts = {}
    # 数量和预算只按明示单位采集，20人、32GB 等都不是采购数量。
    money = MONEY.search(text)
    if money and not re.search(r"[-－负]\s*$", text[:money.start()]) and all(float(n.replace(",","")) > 0 for n in re.findall(r"\d[\d,]*(?:\.\d+)?", money.group())):
        facts["budget"] = money.group().strip()
    counts = [m for m in QUANTITY.finditer(text) if not re.search(r"已有|现有|保留|复用", re.split(r"[，,。；;]", text[:m.start()])[-1])]
    if meeting(profile) or re.search(r"会议设备|会议室", text):
        counts = [m for m in counts if m[2] == "间"]
    if counts:
        facts["rooms_count"] = "、".join(m.group() for m in counts)
    if re.search(r"会议室|会议设备|会议系统", text):
        facts["room_size"] = "会议室设备"
    clauses = [v.strip() for v in re.split(r"[，,。；;]", text) if v.strip()]
    names = [name for clause in clauses if not re.search(r"已有|不要|不需要|沿用|现有|不买|禁止", clause)
             for name in EQUIPMENT.findall(clause)]
    if names and field not in ("special", "capacity"):
        facts["equipment_types"] = list(dict.fromkeys(names))
        if not known(profile.get("room_size")):
            facts.setdefault("room_size", names[0])
    specs = re.findall(r"(?:\d+\s*[-–至到]\s*)?\d+\s*人(?:以内|以上)?|\d+(?:\.\d+)?\s*(?:GB|TB|英寸|寸|核)(?:内存|硬盘)?", text, re.I)
    if meeting(profile) or meeting(facts):
        specs = [v for v in specs if "人" in v]
    if specs:
        facts["capacity"] = "、".join(specs)
    usage = re.search(r"(?:主要用于|用于|主要用来)([^，。；！？,;]{2,40})|培训讲座|教学培训|远程视频会议|日常办公|数据分析", text)
    if usage:
        facts["usage"] = usage[1] or usage[0]
    if field != FINAL:
        constraints = [c for c in clauses if re.search(r"上门|售后|质保|保修|已有|沿用|复用|禁止|不允许|不得|不能|不要|不打孔|兼容|只(?:能|用|允许)有线", c)]
        if constraints:
            facts["special"] = "；".join(constraints)
    return facts


def advance(messages, profile, extract=None, has_plan=False):
    """返回下一道问题；None 表示进入最终选型。"""
    text = messages[-1]["content"].strip()
    previous = next((m for m in reversed(messages[:-1]) if m.get("role") == "assistant" and not m.get("failed")), {})
    field = question_key(previous) or next_field(profile)
    generating = bool(GENERATE.search(text))
    if generating and (text.startswith("请根据目前") or re.fullmatch(r"(?:请|帮我)?(?:直接|重新)?(?:生成|给出|出一份)(?:低中高|三档|采购)?(?:采购)?(?:方案|清单)[。！! ]*", text)):
        if has_plan:
            return None
        return ask(next_field(profile), profile)
    if has_plan and not question_key(previous):
        # 继续修改已经生成的方案时，带上原表单和本轮更正重新选型。
        if not re.search(r"[?？]", text):
            facts = local_facts(text, "", profile)
            if "special" in facts:
                facts["special"] = merge_special(profile.get("special"), facts["special"])
            profile.update(facts)
        return None
    choices = previous.get("quickReplies") or CHOICES[field]
    selected = text in choices or text in CHOICES[field]
    if field == FINAL and question_key(previous) == FINAL:
        asks_feasibility = bool(re.search(r"能否|能不能|可否|是否可以|可以.+吗", text))
        if text.rstrip("。！!") in ("有", "有的", "是", "是的", "还有", "需要") or (re.search(r"[？?]$",text) and not asks_feasibility):
            return ask(FINAL, profile, "可以写明安装限制、兼容要求或售后期限。")
        requirement = "需供应商确认：" + text.rstrip("？?") if asks_feasibility else text
        profile["special"] = merge_special(profile.get("special"), requirement)
        revisions = local_facts(text, FINAL, profile)
        if "预算" in text and "budget" in revisions:
            profile["budget"] = revisions["budget"]
        if re.search(r"数量改|数量调|改为采购|改为购买", text) and "rooms_count" in revisions:
            profile["rooms_count"] = revisions["rooms_count"]
        missing = next_field(profile)
        if missing != FINAL:
            return ask(missing, profile)
        return None
    key = ALIASES.get(field, field)
    if not selected and (re.search(r"[？?]$", text) or text in ("什么意思", "怎么选")):
        return ask(field, profile, "可以选择下方选项，也可以填写实际情况。")
    facts = local_facts(text, field, profile)
    if selected or UNDECIDED.search(text) and len(text) <= 12:
        facts[key] = [text] if key == "equipment_types" else text
    else:
        # 长句可一次补充多项，抽取只接受用户原话中的值。
        if extract and (len(text) > 16 or re.search(r"[，,；;]", text)):
            for k,v in extract(text, field, profile).items():
                if k in FIELDS and isinstance(v,str) and v.strip() and v.strip() in text:
                    if k != "rooms_count" or not re.fullmatch(r".*人(?:以内|以上)?",v.strip()):
                        facts.setdefault(k,[v.strip()] if k == "equipment_types" else v.strip())
        if key not in facts:
            if key in ("rooms_count", "budget") and re.fullmatch(r"[1-9]\d*", text):
                if field == "meeting_rooms":
                    facts[key] = text + "间"
            elif key == "capacity" and set(facts) == {"special"} and re.search(r"兼容|接口|尺寸", text):
                facts[key] = text
            elif key not in ("rooms_count","budget") and not facts:
                facts[key] = [text] if key == "equipment_types" else text
    if "special" in facts:
        facts["special"] = merge_special(profile.get("special"), facts["special"])
    profile.update(facts)
    following = next_field(profile)
    prefix = ""
    if following == field and key not in facts:
        prefix = {"rooms_count":"请写明数量和单位，例如「2套」。", "meeting_rooms":"请填写正整数，例如「2间」。", "budget":"请填写金额和单位，或选择预算待定。"}.get(field, "")
    return ask(following, profile, prefix)
