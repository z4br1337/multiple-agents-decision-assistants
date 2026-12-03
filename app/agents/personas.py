from dataclasses import dataclass


@dataclass(frozen=True)
class Persona:
    """入职内阁的一位票拟大臣：其职掌维度、核心立场与重点关切。"""
    key: str
    name: str
    angle: str
    stance: str
    focus: str
    has_veto: bool = False


# 按「决策维度」切分，而不是按信息源切分。
DEFAULT_PERSONAS = [
    Persona(
        key="job",
        name="岗位与发展",
        angle="岗位真实性与成长空间",
        stance="这个岗值不值得干",
        focus=(
            "岗位真实性（JD 描述与实际工作是否一致，如『管培生』实为一线销售）、"
            "用工性质对履历的影响（正式/外包/派遣/实习）、人岗匹配与补齐成本、"
            "成长路径与晋升通道、三年后的可迁移性、与其他 offer/升学/考公的机会成本"
        ),
    ),
    Persona(
        key="comp",
        name="薪酬与成本",
        angle="真实收入与隐性成本",
        stance="这笔交易划不划算",
        focus=(
            "现金结构（base、绩效占比与发放条件、年终奖、试用期折扣、期权行权与回购）、"
            "真实时薪（结合工时识别『高薪靠加班堆』）、隐性成本（通勤/租房/异地安置/设备/培训费）、"
            "条款陷阱（绩效模糊、奖金兜底、单方调岗调薪）、同城同岗市场分位（引用本地薪酬数据集并标注口径）"
        ),
    ),
    Persona(
        key="compliance",
        name="权益与合规",
        angle="合同与用工形式风险",
        stance="有没有坑、能不能维权",
        focus=(
            "用工主体一致性（签约方/用工方/发薪方/社保方是否同一）、用工形式识别（外包伪装派遣、实习实为用工）、"
            "合同要件（期限、试用期长度与工资下限、岗位职责、工时休假）、"
            "高危条款（培训服务期违约金、过宽竞业、押金与证件扣押、空白合同、阴阳合同）、"
            "歧视性内容、公开合规记录。输出必须分级：redline/high/notice，命中 redline 行使封驳权"
        ),
        has_veto=True,
    ),
    Persona(
        key="stability",
        name="组织与稳定",
        angle="企业存续与工作环境",
        stance="这家公司会不会塌",
        focus=(
            "存续风险（成立年限、融资阶段、参保人数变化、主营业务是否清晰）、"
            "人员稳定性（岗位反复重启招聘、核心团队变动、离职信号）、"
            "工作环境（加班强度、休假执行、远程政策、汇报层级）、"
            "口碑可信度（UGC 必须标注来源与样本量、与公开信息交叉验证、低置信度显式声明）"
        ),
    ),
]

PERSONA_MAP = {p.key: p for p in DEFAULT_PERSONAS}

CHIEF_KEY = "chief"
CHIEF_NAME = "决策汇总"
