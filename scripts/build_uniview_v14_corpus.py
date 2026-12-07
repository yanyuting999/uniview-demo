"""Build the coherent v14 UniView demonstration corpus.

The corpus is deliberately authored as a consistent operating scenario.  It
keeps the stable August 14 event values, adds complete three-day automatic
monitoring, and emits documents, task ontology, evidence-grounded triples and
graph edges from one source of truth.
"""
from __future__ import annotations

import json
import re
from collections import Counter
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
CORPUS = DATA / "corpus_demo10"
VERSION = "binhe-operations-corpus-en-1"


TIMES = ("02:00", "04:00", "06:00", "08:00", "10:00", "12:00", "14:00", "16:00", "18:00", "20:00")
DATES = ("2026-08-13", "2026-08-14", "2026-08-15")
STATIONS = ("S-UP1", "S-BEC", "S-HHXG", "S-BEI", "S-BAY", "S-WEST")


def _series(*values: str) -> dict[str, tuple[float, float, float]]:
    return {time: tuple(float(part) for part in value.split("/")) for time, value in zip(TIMES, values)}


MONITORING = {
    "2026-08-13": {
        "S-UP1": _series("0.39/1.39/6.1", "0.40/1.40/6.1", "0.40/1.40/6.1", "0.41/1.41/6.0", "0.41/1.42/6.0", "0.42/1.42/6.0", "0.42/1.43/6.0", "0.42/1.43/6.0", "0.41/1.42/6.0", "0.40/1.41/6.1"),
        "S-BEC": _series("0.48/1.70/6.0", "0.50/1.73/6.0", "0.83/2.50/5.6", "0.73/2.25/5.6", "0.60/1.95/5.7", "0.54/1.80/5.8", "0.51/1.73/5.9", "0.50/1.70/5.9", "0.49/1.68/6.0", "0.48/1.69/6.0"),
        "S-HHXG": _series("0.58/1.96/5.9", "0.60/1.98/5.9", "0.62/2.02/5.8", "0.70/2.22/5.7", "0.90/2.65/5.5", "0.84/2.50/5.5", "0.74/2.28/5.6", "0.66/2.15/5.7", "0.60/2.04/6.0", "0.58/1.98/6.0"),
        "S-BEI": _series("0.32/1.14/7.0", "0.33/1.15/7.0", "0.33/1.16/7.1", "0.34/1.17/7.1", "0.34/1.18/7.0", "0.35/1.19/7.0", "0.35/1.19/6.9", "0.35/1.18/6.9", "0.33/1.17/7.0", "0.32/1.16/7.0"),
        "S-BAY": _series("0.26/1.38/6.9", "0.27/1.39/6.9", "0.27/1.40/6.8", "0.28/1.41/6.8", "0.28/1.42/6.8", "0.28/1.43/6.7", "0.29/1.44/6.7", "0.29/1.43/6.8", "0.27/1.41/6.9", "0.27/1.40/6.9"),
        "S-WEST": _series("0.60/2.04/5.9", "0.61/2.06/5.9", "0.62/2.08/5.8", "0.63/2.10/5.8", "0.65/2.15/5.7", "0.66/2.18/5.7", "0.68/2.22/5.6", "0.66/2.18/5.7", "0.63/2.10/5.8", "0.62/2.08/5.9"),
    },
    "2026-08-14": {
        "S-UP1": _series("0.41/1.43/6.0", "0.41/1.43/6.0", "0.42/1.44/6.0", "0.42/1.44/6.0", "0.43/1.45/5.9", "0.43/1.45/5.9", "0.44/1.46/5.9", "0.44/1.46/5.9", "0.43/1.45/6.0", "0.42/1.44/6.0"),
        "S-BEC": _series("0.55/1.82/5.8", "0.57/1.86/5.8", "2.86/6.70/5.3", "1.92/4.85/5.0", "1.20/3.40/4.8", "0.82/2.50/4.7", "0.70/2.22/4.8", "0.62/2.04/4.9", "0.56/1.90/5.0", "0.53/1.86/5.1"),
        "S-HHXG": _series("0.63/2.05/5.6", "0.65/2.09/5.6", "0.70/2.19/5.5", "0.88/2.58/5.2", "3.08/6.25/4.1", "2.44/5.20/3.8", "1.92/4.46/3.9", "1.52/3.72/4.0", "1.21/3.18/4.2", "1.02/2.85/4.4"),
        "S-BEI": _series("0.33/1.16/7.0", "0.33/1.17/7.0", "0.34/1.18/7.1", "0.34/1.19/7.0", "0.35/1.20/7.0", "0.35/1.21/6.9", "0.36/1.22/6.9", "0.35/1.20/6.9", "0.34/1.19/7.0", "0.33/1.18/7.0"),
        "S-BAY": _series("0.27/1.40/6.9", "0.27/1.41/6.9", "0.28/1.42/6.8", "0.28/1.43/6.8", "0.29/1.45/6.7", "0.29/1.46/6.7", "0.30/1.48/6.6", "0.29/1.46/6.7", "0.28/1.43/6.8", "0.28/1.42/6.8"),
        "S-WEST": _series("0.62/2.10/5.8", "0.63/2.12/5.8", "0.64/2.16/5.7", "0.65/2.20/5.7", "0.68/2.28/5.6", "0.70/2.34/5.5", "0.72/2.40/5.5", "0.69/2.32/5.6", "0.66/2.20/5.7", "0.65/2.18/5.7"),
    },
    "2026-08-15": {
        "S-UP1": _series("0.40/1.40/6.1", "0.40/1.40/6.1", "0.41/1.41/6.1", "0.41/1.42/6.0", "0.42/1.43/6.0", "0.42/1.43/6.0", "0.42/1.44/6.0", "0.42/1.43/6.0", "0.41/1.42/6.1", "0.41/1.42/6.1"),
        "S-BEC": _series("0.49/1.68/5.9", "0.48/1.64/6.0", "0.47/1.61/6.0", "0.46/1.58/6.1", "0.45/1.55/6.1", "0.44/1.52/6.1", "0.43/1.50/6.1", "0.42/1.48/6.2", "0.42/1.46/6.2", "0.41/1.45/6.2"),
        "S-HHXG": _series("0.95/2.65/4.5", "0.88/2.51/4.7", "0.82/2.40/4.8", "0.76/2.30/4.9", "0.71/2.20/5.0", "0.67/2.11/5.0", "0.63/2.03/5.1", "0.61/1.99/5.1", "0.59/1.96/5.2", "0.58/1.94/5.2"),
        "S-BEI": _series("0.31/1.12/7.1", "0.31/1.13/7.1", "0.32/1.14/7.2", "0.32/1.15/7.2", "0.33/1.16/7.1", "0.33/1.17/7.1", "0.34/1.18/7.0", "0.33/1.17/7.1", "0.32/1.15/7.1", "0.32/1.14/7.1"),
        "S-BAY": _series("0.26/1.37/7.0", "0.26/1.38/7.0", "0.27/1.39/6.9", "0.27/1.40/6.9", "0.28/1.41/6.8", "0.28/1.42/6.8", "0.29/1.43/6.8", "0.28/1.42/6.8", "0.27/1.40/6.9", "0.27/1.39/6.9"),
        "S-WEST": _series("0.61/2.06/5.9", "0.62/2.08/5.9", "0.63/2.12/5.8", "0.64/2.16/5.8", "0.66/2.20/5.7", "0.67/2.24/5.7", "0.69/2.28/5.6", "0.67/2.24/5.7", "0.64/2.14/5.8", "0.63/2.12/5.8"),
    },
}


def make_monitoring_text() -> str:
    rows = ["| 日期时间 | S-UP1 | S-BEC | S-HHXG | S-BEI | S-BAY | S-WEST |", "|---|---|---|---|---|---|---|"]
    for date in DATES:
        for time in TIMES:
            cells = [f"{date[5:] } {time}"]
            for station in STATIONS:
                values = MONITORING[date][station][time]
                cells.append("/".join(f"{value:g}" for value in values))
            rows.append("| " + " | ".join(cells) + " |")
    table = "\n".join(rows)
    return f"""# D1 滨河流域自动水质监测三日连续台账

监测周期为 2026 年 8 月 13 日 00:00 至 2026 年 8 月 15 日 24:00。S-UP1、S-BEC、S-HHXG、S-BEI、S-BAY 和 S-WEST 均为固定自动水质站，氨氮、总氮和溶解氧每 15 分钟采集一次；本台账列示各日 02:00 至 20:00 的十个两小时归档时点，数值为整点前 30 分钟有效数据的均值。

每个单元格依次为 NH3-N/TN/DO，单位均为 mg/L。

{table}

8 月 14 日 06:12，S-BEC 自动站发送氨氮异常提示；8 月 14 日 10:00，S-HHXG 自动站记录到当日氨氮最高值。8 月 15 日各站继续执行两小时归档频率。

S-BAY 自动站于 8 月 14 日 06:00 同步采集叶绿素 a 样品，检测值为 4.1 μg/L。叶绿素 a 不进入两小时常规在线台账，单独保存在生态监测记录中。
"""


DOCS = {
    "D2": ("D2_e17_outlet_log.md", "E-17 排口运行与留样记录", "environmental_record", """# D2 E-17 排口运行与留样记录

E-17 设在滨河精细化工有限公司 450 m³ 末端调节池出水管线上，配置电磁流量计 FT-17、气动切断阀 XV-17 和自动留样器 AS-17。E-17 出水经企业外排管进入 R-BEC 右岸护砌段。

2026 年 8 月 13 日，B-4 批次设备清洗完成后，XV-17 于 04:50 开启、05:30 关闭，时段平均流量为 2500 m³/h。05:05 取得混合样 E17-0813-0505，NH3-N 为 9.8 mg/L，TN 为 24.6 mg/L。

2026 年 8 月 14 日，B-4 批次 01:40 至 04:50 的高盐清洗废液进入末端调节池。XV-17 于 05:20 开启、06:25 关闭，时段平均流量为 4200 m³/h。05:20 混合样 E17-0814-0520 的 NH3-N 为 19.954 mg/L，TN 为 42.812 mg/L，电导率为 13.84 mS/cm，氯离子为 1108.4 mg/L。

2026 年 8 月 15 日，XV-17 保持关闭，调节池存水由回流泵送入厂内处理系统。08:00 池内工艺控制样 E17-0815-T01 的 NH3-N 为 8.7 mg/L，TN 为 21.4 mg/L，电导率为 6.2 mS/cm，氯离子为 486 mg/L。

8 月 14 日 06:40 取得关阀确认样 E17-0814-0640，NH3-N 为 18.7 mg/L，TN 为 40.1 mg/L，电导率为 13.55 mS/cm，氯离子为 1084 mg/L。该样品记录于 FT-17 停止计量后的排口管段清空检查单。
"""),
    "D3": ("D3_o09_pump_log.md", "O-09 泵站运行、液位与留样记录", "environmental_record", """# D3 O-09 泵站运行、液位与留样记录

O-09 由老城区排水管理所运行维护，位于老城区截流支管末端，湿井有效容积为 96 m³，配置两台 55 kW 潜水泵 P-1 和 P-2。湿井液位达到 2.40 m 时自动启泵，降至 0.95 m 时自动停泵；P-1 为常用泵，P-2 为备用泵。出水经 DN600 压力管进入 R-HHXG 左岸汇入口。

2026 年 8 月 13 日，P-1 分别在 00:18—00:41、02:26—02:52、04:09—04:35、05:54—06:19、08:16—08:43、11:02—11:28、14:07—14:34、17:21—17:47 运行，单次泵送流量为 46—53 m³/h。03:50 留样 O09-0813-0350 的 NH3-N 为 0.30 mg/L，TN 为 1.39 mg/L，电导率为 0.6 mS/cm。

2026 年 8 月 14 日，P-1 在 04:18—04:46、05:32—05:58、07:03—07:31、09:46—10:14、12:38—13:06、16:15—16:44 运行，单次泵送流量为 47—54 m³/h。03:50 留样 O09-0814-0350 的 NH3-N 为 0.31 mg/L、TN 为 1.42 mg/L；07:20 留样 O09-0814-0720 的 NH3-N 为 0.29 mg/L、TN 为 1.36 mg/L；两个样品电导率均为 0.6 mS/cm，氯离子均低于 90 mg/L。

2026 年 8 月 15 日，P-1 自动运行 9 次，累计运行 3 小时 54 分钟，累计提升水量 196 m³。04:00 留样 O09-0815-0400 的 NH3-N 为 0.28 mg/L、TN 为 1.34 mg/L；12:00 留样 O09-0815-1200 的 NH3-N 为 0.27 mg/L、TN 为 1.31 mg/L。

8 月 14 日 07:10，巡查组记录湿井液位 1.18 m，P-1 停泵待命，P-2 完好，格栅前无堵塞，溢流口干燥，阀门井无外溢痕迹。
"""),
    "D4": ("D4_a03_irrigation_drain.md", "A-03 灌溉排水沟运行与水样记录", "environmental_record", """# D4 A-03 灌溉排水沟运行与水样记录

A-03 是灌区 3 号田块的尾水沟，由农田水务站运行管理，沟渠汇入 S-UP1 上游 0.60 km 处的支渠。沟口安装超声流量计 Q-A03，灌溉阀组由农田水务站按排班控制。

2026 年 8 月 13 日，3 号田块 21:30 开始轮灌，22:50 停止进田供水；A-03 回水从 22:05 持续至 00:15，沟口最大流量为 0.038 m³/s。23:00 样品 A03-0813-2300 的 NH3-N 为 0.29 mg/L，TN 为 1.58 mg/L。

2026 年 8 月 14 日，3 号田块 04:40—06:10 轮灌，A-03 回水时段为 05:00—07:40，平均流量为 0.031 m³/s。05:40 样品 A03-0814-0540 的 NH3-N 为 0.27 mg/L、TN 为 1.51 mg/L、电导率为 0.4 mS/cm、氯离子低于 75 mg/L；09:40 样品 A03-0814-0940 的 NH3-N 为 0.25 mg/L、TN 为 1.46 mg/L、电导率为 0.4 mS/cm、氯离子低于 75 mg/L。

2026 年 8 月 15 日，3 号田块 05:20—06:40 轮灌，A-03 回水从 05:45 持续至 07:30，平均流量为 0.028 m³/s。06:00 样品 A03-0815-0600 的 NH3-N 为 0.26 mg/L、TN 为 1.49 mg/L、电导率为 0.4 mS/cm；10:00 样品 A03-0815-1000 的 NH3-N 为 0.24 mg/L、TN 为 1.43 mg/L、电导率为 0.4 mS/cm。

8 月 14 日 07:35，沟口流量为 0.006 m³/s，水务站记录该轮灌结束。A-03 沟口未设置工业接管口。
"""),
    "D5": ("D5_spatial_survey.md", "滨河流域河网、设施位置与里程测绘资料", "spatial_registry", """# D5 滨河流域河网、设施位置与里程测绘资料

R-BEC 自上游分水闸至与 R-HHXG 汇口的测绘长度为 12.4 km，里程以两河汇口为 0.0 km、向上游递增。A-03 支渠汇入口位于上游 12.4 km 处，S-UP1 位于上游 11.8 km 处，E-17 位于上游 9.6 km 处，P-02 位于上游 7.4 km 处，S-BEC 位于上游 6.0 km 处。

E-17 至 S-BEC 的沿河距离为 3.6 km。E-17 排口中心线距常水位岸线 1.8 m。P-02 位于 E-17 下游 2.2 km，P-02 属于园区雨水系统，E-17 属于生产废水系统。

R-HHXG 自与 R-BEC 汇口至下游控制闸的测绘长度为 15.1 km。O-09 汇入口位于 R-HHXG 下游 6.7 km 处，S-HHXG 位于下游 14.7 km 处。S-BEC 至 S-HHXG 的沿河距离为 20.7 km，其中 R-BEC 河段为 6.0 km，R-HHXG 河段为 14.7 km。

S-BEI 位于北郊支流 R-BEI 的 4.2 km 处，R-BEI 流向北部蓄滞塘。S-BAY 位于入海口外侧 R-BAY 潮汐监测段，距 R-HHXG 下游控制闸直线距离 18.6 km。S-WEST 位于西部园区 R-WEST 河段，R-WEST 汇入西部调蓄湖后进入灌排渠系。

园区地下管线图显示，P-02 阀门井距 E-17 阀门井 186 m，两井之间没有连通管。O-09 压力管、A-03 灌溉支渠和 E-17 外排管分别接入不同的汇水单元。
"""),
    "D6": ("D6_hydrology_segments.md", "滨河水文调度、流量与分段传播时间记录", "hydrology_record", """# D6 滨河水文调度、流量与分段传播时间记录

2026 年 8 月 13 日 04:00—14:00，R-BEC 平均流量为 9.6 m³/s，平均流速为 1.28 m/s；R-HHXG 平均流量为 10.9 m³/s，平均流速为 1.37 m/s。R-BEC 上游分水闸和 R-HHXG 下游控制闸保持常规开度，无倒灌记录。S-UP1 至 S-BEC 的传播时间为 75—92 分钟；E-17 至 S-BEC 为 36—47 分钟；S-BEC 至 O-09 汇入口为 76—90 分钟；O-09 汇入口至 S-HHXG 为 148—170 分钟；S-BEC 至 S-HHXG 为 224—260 分钟。

2026 年 8 月 14 日 04:00—14:00，R-BEC 平均流量为 9.8 m³/s，平均流速为 1.33 m/s；R-HHXG 平均流量为 11.2 m³/s，平均流速为 1.45 m/s。R-BEC 上游分水闸和 R-HHXG 下游控制闸保持常规开度，无倒灌记录。水温为 24.1—24.8 ℃。S-UP1 至 S-BEC 的传播时间为 70—86 分钟；E-17 至 S-BEC 为 35—45 分钟；S-BEC 至 O-09 汇入口为 72—84 分钟；O-09 汇入口至 S-HHXG 为 148—166 分钟；S-BEC 至 S-HHXG 为 220—250 分钟。

2026 年 8 月 15 日 04:00—14:00，R-BEC 平均流量为 9.4 m³/s，平均流速为 1.22 m/s；R-HHXG 平均流量为 10.8 m³/s，平均流速为 1.34 m/s。R-BEC 上游分水闸和 R-HHXG 下游控制闸保持常规开度，无倒灌记录。S-UP1 至 S-BEC 的传播时间为 80—98 分钟；E-17 至 S-BEC 为 38—50 分钟；S-BEC 至 O-09 汇入口为 80—96 分钟；O-09 汇入口至 S-HHXG 为 150—175 分钟；S-BEC 至 S-HHXG 为 230—271 分钟。

8 月 13 日、8 月 14 日和 8 月 15 日均由河道管理所完成 ADCP 走航断面复核。分段传播时间由当日断面间距、主槽流速和汇口混合段流速计算。
"""),
    "D7": ("D7_laboratory_analysis.md", "8 月 14 日水样实验室分析报告", "laboratory_report", """# D7 8 月 14 日水样实验室分析报告

实验室批次号为 WQ-20260814-03，覆盖 E-17 排口混合样、E-17 关阀确认样、S-BEC 河道复核样、S-HHXG 河道复核样、O-09 泵站样和 A-03 排水沟样。样品接收时间为 07:25—11:10，样品在 4 ℃冷藏条件下完成交接。

E17-0814-0520 的 NH3-N 为 19.954 mg/L，TN 为 42.812 mg/L，电导率为 13.84 mS/cm，氯离子为 1108.4 mg/L。E17-0814-0640 的 NH3-N 为 18.7 mg/L，TN 为 40.1 mg/L，电导率为 13.55 mS/cm，氯离子为 1084 mg/L。

S-BEC-0814-0600 的 NH3-N 为 2.86 mg/L，TN 为 6.70 mg/L，电导率为 2.0 mS/cm，氯离子为 176 mg/L。S-HHXG-0814-1000 的 NH3-N 为 3.08 mg/L，TN 为 6.25 mg/L，电导率为 1.9 mS/cm，氯离子为 171 mg/L。O09-0814-0350 的 NH3-N 为 0.31 mg/L、TN 为 1.42 mg/L；A03-0814-0540 的 NH3-N 为 0.27 mg/L、TN 为 1.51 mg/L。

氨氮采用 WQ-NH3-02，总氮采用 WQ-TN-04，氯离子采用 WQ-CL-01，电导率采用 WQ-EC-03。批次空白均低于方法检出限；氨氮加标回收率为 97.2%—102.8%，总氮加标回收率为 96.5%—103.4%，平行样相对偏差为 0.8%—2.6%。

S-BEC-0814-0200 背景样的 NH3-N 为 0.55 mg/L，TN 为 1.82 mg/L，电导率为 0.4 mS/cm，氯离子为 50 mg/L。该样品与 E17-0814-0520 同批完成电导率和氯离子分析。
"""),
    "D8": ("D8_incident_response.md", "2026 年 8 月 14 日滨河水质异常处置记录", "response_record", """# D8 2026 年 8 月 14 日滨河水质异常处置记录

06:12，S-BEC 自动站发出氨氮异常提示，事件编号登记为 BH-20260814-01。值班平台通知园区环保值班员、河道巡查组和实验室值班人员。

06:25，企业环保值班员关闭 E-17 气动切断阀 XV-17，锁定手动旁路阀位置，停止末端调节池对外排放。06:32，B-4 车间停止向调节池继续进水；06:40，现场取得 E17-0814-0640 确认样。

07:10，巡查组完成 O-09 现场检查；07:35，巡查组完成 A-03 沟口检查。两处现场分别留存设备状态、沟口或井内液位、照片和坐标记录。

08:10、12:10、18:10，巡查人员在 S-BEC 和 S-HHXG 采集复核样。自动站在 08:00、10:00、12:00、14:00、16:00、18:00、20:00 持续上传两站数据。

8 月 15 日 00:30，企业完成 E-17 阀门铅封、FT-17 流量计封存和调节池液位检查。事件转入 24 小时复测阶段。
"""),
    "D9": ("D9_water_quality_thresholds.md", "滨河水环境预警与恢复判定标准", "policy_document", """# D9 滨河水环境预警与恢复判定标准

自动站 NH3-N 高于本站前 24 小时中位值三倍，或 NH3-N 高于 2.0 mg/L 时，平台生成氨氮异常提示。异常提示记录站点、时间、指标值和触发条件。

DO 低于 4.0 mg/L 且连续两个自动监测周期均低于 4.0 mg/L 时，登记溶解氧预警。DO 低于 3.0 mg/L 时，登记严重低氧。

叶绿素 a 高于 30 μg/L 且持续 72 小时以上时，登记藻类暴发风险。叶绿素 a 的单次测定结果记录采样时间、站点和检测值。

恢复判定采用 DO 回升至不低于 4.0 mg/L，且后续两个自动监测周期不低于 4.0 mg/L 的条件。恢复记录保存对应的自动站数据和复核样数据。

本标准适用于滨河流域自动站、人工复核样和事件处置后的连续复测记录。
"""),
    "D10": ("D10_ecological_followup.md", "处置后生态复测与现场巡查记录", "environmental_record", """# D10 处置后生态复测与现场巡查记录

2026 年 8 月 14 日 12:20、14:20、16:20、18:20，S-HHXG 巡查人员完成水面、岸边和浅滩巡查。巡查表记录水色正常、未见鱼类死亡、未见明显藻类聚集。

8 月 14 日 16:00，S-HHXG 自动站 DO 为 4.0 mg/L；18:00 自动站 DO 为 4.2 mg/L；20:00 自动站 DO 为 4.4 mg/L。8 月 15 日 02:00、04:00、06:00 的 DO 分别为 4.5 mg/L、4.7 mg/L、4.8 mg/L。

8 月 14 日 06:00，S-BAY 叶绿素 a 为 4.1 μg/L。8 月 14 日 18:20，S-HHXG 叶绿素 a 复测值为 12.4 μg/L。叶绿素 a 样品由实验室批次 WQ-20260814-05 分析。

8 月 15 日 10:20，S-HHXG 现场水面无油膜、无漂浮性泡沫，岸边未发现新增排水口。巡查照片编号为 HHXG-0815-1020-01 至 HHXG-0815-1020-04。

8 月 15 日 18:20，S-BEC 和 S-HHXG 完成事件后最后一轮人工复核采样，样品送交 WQ-20260815-04 批次。
"""),
    "D11": ("D11_meteorology_rainfall.md", "P-01 园区气象站与降雨记录", "meteorological_record", """# D11 P-01 园区气象站与降雨记录

P-01 气象站位于滨河工业园综合楼屋顶，由园区综合监控平台运行维护，距 E-17 排口 0.9 km，距 A-03 沟口 2.6 km。气象站记录降雨量、气温、风向和风速，雨量计分辨率为 0.2 mm。

2026 年 8 月 13 日 20:00 至 8 月 14 日 24:00，各小时累计降雨量均为 0.0 mm。8 月 14 日 04:00—12:00 气温为 23.8—26.1 ℃，风向为东南偏东，平均风速为 1.4—2.6 m/s。

2026 年 8 月 15 日 00:00 至 24:00，各小时累计降雨量均为 0.0 mm。8 月 15 日 04:00—12:00 气温为 22.9—25.4 ℃，平均风速为 1.1—2.1 m/s。

P-01 数据由园区综合监控平台每 10 分钟归档一次，日报保留小时累计雨量和最大 10 分钟雨强。8 月 13 日至 8 月 15 日没有触发暴雨泵站联动。

气象站设备编号为 MET-P01-02，8 月 13 日 20:00 至 8 月 15 日 24:00 设备状态为运行。
"""),
    "D12": ("D12_instrument_calibration.md", "水质在线分析仪维护与校准记录", "calibration_record", """# D12 水质在线分析仪维护与校准记录

2026 年 8 月 13 日 23:00，S-BEC、S-HHXG、S-UP1、S-BEI、S-BAY 和 S-WEST 站房完成日常零点核查。氨氮、总氮和溶解氧分析模块均使用相应标准液完成零点和跨度检查。

8 月 14 日 00:20，实验室质控批次 D12-CAL-0814 建立。氨氮标准样回收率为 98.6%，总氮标准样回收率为 101.2%，溶解氧仪膜帽响应时间为 21 秒。

8 月 14 日 13:30，S-BEC 站房更换氨氮分析模块试剂管路，维护期间在线采集未中断；维护后 14:00 校验样结果为 1.00 mg/L，实测值为 1.01 mg/L。

8 月 15 日 01:10，S-HHXG 站房完成异常事件后的比对检查。NH3-N 0.80 mg/L 校验样实测值为 0.79 mg/L，TN 2.50 mg/L 校验样实测值为 2.53 mg/L，DO 5.00 mg/L 校验样实测值为 4.98 mg/L。

维护记录由站房设备管理员和实验室质控员共同签字，质控批次号为 D12-CAL-0814。
"""),
    "D13": ("D13_wastewater_process.md", "滨河精细化工废水处理设施与工艺运行记录", "process_record", """# D13 滨河精细化工废水处理设施与工艺运行记录

滨河精细化工有限公司的生产废水来自 B-4 精细化工车间、设备清洗间和原料暂存区地坪冲洗点。集水井、提升泵、末端调节池、厂内处理系统和生化单元均由该企业建设、运行和维护。废水先进入 80 m³ 集水井，再经提升泵进入 450 m³ 末端调节池；调节池出水可送往厂内处理系统，也可经 E-17 外排管进入 R-BEC。

B-4 工序包括反应釜投料、反应、溶剂回收、设备水洗和批次切换。水洗阶段的含盐清洗废液进入集水井，经提升泵进入末端调节池。

2026 年 8 月 14 日 01:40—04:50，B-4 完成批次切换和设备水洗。04:55，调节池在线电导率为 12.9 mS/cm，NH3-N 在线仪表为 18.6 mg/L。

8 月 14 日 09:30，调节池出水改为全部回流厂内处理系统。8 月 15 日 16:00，厂内生化单元进水 NH3-N 为 7.9 mg/L，出水 NH3-N 为 1.2 mg/L。

调节池液位计为 LT-17，B-4 清洗废液进池流量由 FT-B4-03 计量，E-17 外排流量由 FT-17 计量。
"""),
    "D14": ("D14_investigation_procedure.md", "滨河水质异常调查与证据留存规程", "procedure_document", """# D14 滨河水质异常调查与证据留存规程

异常调查由园区环保值班员、河道巡查组、实验室值班人员和企业环境管理员共同参与。值班平台负责保留自动站原始数据，企业环境管理员负责提供排口运行、阀门状态和处理设施运行记录。

调查资料按自动监测、人工采样、排口运行、泵站运行、农业排水、水文调度、气象、实验室分析和现场处置分类归档。每份记录包含日期、时间、地点、责任岗位、原始数值或现场状态。

人工复核样的样品编号由点位代码、日期和采样时间组成。排口样、泵站样、沟渠样、河道样和标准样分别使用不同的样品类别代码。

涉及阀门关闭、泵站检查、灌溉结束、现场巡查和复测采样的动作，执行人员在移动端填写动作时间、对象、照片编号和现场记录。水文计算表保留河段长度、流速、闸门状态和分段传播时间。

事件资料由园区环境管理档案室按事件编号汇总，自动站数据、实验室报告和现场照片使用相同事件编号关联。
"""),
    "D15": ("D15_p02_rainwater_system.md", "P-02 园区雨水系统运行与维护记录", "facility_record", """# D15 P-02 园区雨水系统运行与维护记录

P-02 是滨河工业园道路和屋面雨水管网的末端排口，由滨河工业园运行管理中心维护，雨水提升井有效容积为 120 m³。P-02 阀门井位于 R-BEC 上游 7.4 km 右岸，距 E-17 阀门井 186 m。

2026 年 8 月 13 日，P-02 截流阀处于关闭状态，雨水提升井最高液位为 0.42 m，雨水泵未启动。值班人员于 16:30 清理格栅杂物 3.6 kg。

2026 年 8 月 14 日，P-02 截流阀处于关闭状态，雨水提升井最高液位为 0.39 m，雨水泵未启动。10:15 完成阀门井密封检查，井内无积水外溢。

2026 年 8 月 15 日，P-02 截流阀处于关闭状态，雨水提升井最高液位为 0.36 m，雨水泵未启动。14:20 完成液位传感器功能测试，传感器读数与钢尺复核差值为 0.01 m。

P-02 采用独立雨水管线和独立阀门井，不接入 E-17 末端调节池、FT-17 流量计或 AS-17 自动留样器。
"""),
    "D16": ("D16_independent_water_system_registry.md", "独立水系与外围设施登记资料", "spatial_registry", """# D16 独立水系与外围设施登记资料

北郊支流 R-BEI 自北部丘陵汇水区流入北部蓄滞塘，S-BEI 位于 R-BEI 下游 4.2 km 处。R-BEI 与 R-BEC 之间由道路路基、独立涵闸和分水堤分隔。

R-BAY 为入海口外侧潮汐监测水道，S-BAY 位于 R-BAY 监测段中部。R-BAY 与 R-HHXG 下游控制闸之间直线距离为 18.6 km，沿岸之间无连通排水渠。

R-WEST 位于西部园区，S-WEST 设在西部调蓄湖上游 2.1 km 处。R-WEST 经西部调蓄湖进入灌排渠系，西部园区污水处理厂的 E-99 排口位于 R-WEST 上游 1.4 km 处。

E-99 生化池出水控制点位于污水厂厂界内，不设在 R-WEST 河道断面。2026 年 8 月 14 日 14:00，E-99 生化池出水 NH3-N 为 1.06 mg/L，TN 为 8.2 mg/L，DO 为 2.4 mg/L。

北郊支流、入海口外侧水道和西部园区河道分别由不同的管理单位维护，日常监测数据由各自自动站上传。
"""),
}

DOCS.update({
    "D17": ("D17_b4_batch_wash_ticket.md", "B-4 批次水洗与废液转移记录", "production_record", """# D17 B-4 批次水洗与废液转移记录

2026 年 8 月 13 日，B-4 生产单元完成 BX-0813 批次反应釜清洗。清洗废液由集水井 IW-04 收集，转移泵 P-B4-1 于 03:55—04:35 运行，将废液送入末端调节池。

2026 年 8 月 14 日，B-4 完成 BX-0814 批次切换。01:40 开始设备水洗，04:50 结束水洗；清洗废液累计转入末端调节池 286 m³。

8 月 14 日 04:55，操作员记录末端调节池液位为 3.82 m，电导率在线读数为 12.9 mS/cm，NH3-N 在线读数为 18.6 mg/L。

8 月 14 日 06:32，B-4 停止向集水井新增清洗废液。8 月 15 日，B-4 未安排设备水洗，集水井 IW-04 液位保持在 0.42—0.57 m。

本记录由 B-4 班长、废水处理操作员和环境管理员分别签字，批次单号为 BX-0814-WASH。
"""),
    "D18": ("D18_e17_pipeline_integrity.md", "E-17 外排管线与阀门完整性检查记录", "facility_record", """# D18 E-17 外排管线与阀门完整性检查记录

E-17 外排管线自末端调节池阀门井延伸至 R-BEC 右岸护砌段，全长 418 m，管径为 DN300。管线沿线设 XV-17 气动切断阀、FT-17 电磁流量计和 AS-17 自动留样器。

2026 年 8 月 13 日 16:10，维护人员检查 XV-17 阀杆、执行机构和手动旁路阀，阀门开闭行程为 14 秒，旁路阀处于关闭状态。

2026 年 8 月 14 日 06:25，XV-17 接收关闭指令并完成关阀。06:48，FT-17 瞬时流量读数降至 0 m³/h；07:05，AS-17 采样瓶封存。

2026 年 8 月 15 日 09:20，维护人员完成管线外观、阀门井和排口护砌检查，未见渗漏、破损或旁路接管。XV-17 阀门铅封编号为 SEAL-0815-17。

检查单编号为 E17-MNT-20260815，附阀门行程记录、流量趋势截图和排口照片。
"""),
    "D19": ("D19_o09_equipment_maintenance.md", "O-09 泵站设备维护与能耗记录", "maintenance_record", """# D19 O-09 泵站设备维护与能耗记录

O-09 的 P-1 和 P-2 泵组额定流量均为 55 m³/h，额定扬程为 18 m。P-1 为常用泵，P-2 为备用泵，控制柜按湿井液位启停。

2026 年 8 月 13 日，P-1 累计运行 3 小时 21 分钟，耗电量为 184 kWh；P-2 累计运行时间为 0 分钟。控制柜无过载、缺相或高液位报警。

2026 年 8 月 14 日，P-1 累计运行 2 小时 42 分钟，耗电量为 151 kWh；P-2 累计运行时间为 0 分钟。07:10 检查格栅、湿井和溢流口，格栅截留杂物 2.1 kg。

2026 年 8 月 15 日，P-1 累计运行 3 小时 54 分钟，耗电量为 196 kWh；P-2 累计运行时间为 0 分钟。14:00 完成 P-1 绝缘电阻测试，测试值为 8.6 MΩ。

维护工单编号为 O09-MNT-0813、O09-MNT-0814 和 O09-MNT-0815。
"""),
    "D20": ("D20_a03_irrigation_dispatch.md", "3 号田块灌溉调度与退水计划", "agricultural_record", """# D20 3 号田块灌溉调度与退水计划

3 号田块灌溉面积为 46.8 亩，灌溉水源为北侧灌溉干渠。灌溉进水经 IV-03 阀组控制，田间退水通过 A-03 尾水沟进入上游支渠。

2026 年 8 月 13 日，计划灌溉时段为 21:30—22:50，计划进水量为 132 m³；实际进水量为 128 m³。A-03 回水计划时段为 22:05—00:15。

2026 年 8 月 14 日，计划灌溉时段为 04:40—06:10，计划进水量为 118 m³；实际进水量为 116 m³。A-03 回水计划时段为 05:00—07:40。

2026 年 8 月 15 日，计划灌溉时段为 05:20—06:40，计划进水量为 94 m³；实际进水量为 92 m³。A-03 回水计划时段为 05:45—07:30。

调度单由灌区水务站值班员签发，单号为 IRR-03-0813、IRR-03-0814 和 IRR-03-0815。
"""),
    "D21": ("D21_hydrology_daily_0813.md", "8 月 13 日河道闸门与流量原始记录", "hydrology_record", """# D21 8 月 13 日河道闸门与流量原始记录

2026 年 8 月 13 日 04:00，R-BEC 上游分水闸开度为 1.20 m，R-HHXG 下游控制闸开度为 1.35 m。两处闸门保持常规汛末运行方式。

04:00—14:00，R-BEC ADCP 断面平均流量为 9.6 m³/s，主槽平均流速为 1.28 m/s；R-HHXG ADCP 断面平均流量为 10.9 m³/s，主槽平均流速为 1.37 m/s。

08:00、10:00 和12:00 的水位差分别为 0.42 m、0.40 m 和 0.39 m。两河汇口水面流向保持由 R-BEC 指向 R-HHXG。

巡河记录显示，04:00—14:00 未出现倒灌、闸门临时调度或主槽回流。水温为 23.7—24.3 ℃。

原始记录编号为 HYD-20260813-RB 与 HYD-20260813-RH。
"""),
    "D22": ("D22_hydrology_daily_0814.md", "8 月 14 日河道闸门与流量原始记录", "hydrology_record", """# D22 8 月 14 日河道闸门与流量原始记录

2026 年 8 月 14 日 04:00，R-BEC 上游分水闸开度为 1.20 m，R-HHXG 下游控制闸开度为 1.35 m。两处闸门保持常规汛末运行方式。

04:00—14:00，R-BEC ADCP 断面平均流量为 9.8 m³/s，主槽平均流速为 1.33 m/s；R-HHXG ADCP 断面平均流量为 11.2 m³/s，主槽平均流速为 1.45 m/s。

08:00、10:00 和12:00 的水位差分别为 0.41 m、0.40 m 和 0.38 m。两河汇口水面流向保持由 R-BEC 指向 R-HHXG。

巡河记录显示，04:00—14:00 未出现倒灌、闸门临时调度或主槽回流。水温为 24.1—24.8 ℃。

原始记录编号为 HYD-20260814-RB 与 HYD-20260814-RH。
"""),
    "D23": ("D23_hydrology_daily_0815.md", "8 月 15 日河道闸门与流量原始记录", "hydrology_record", """# D23 8 月 15 日河道闸门与流量原始记录

2026 年 8 月 15 日 04:00，R-BEC 上游分水闸开度为 1.20 m，R-HHXG 下游控制闸开度为 1.35 m。两处闸门保持常规汛末运行方式。

04:00—14:00，R-BEC ADCP 断面平均流量为 9.4 m³/s，主槽平均流速为 1.22 m/s；R-HHXG ADCP 断面平均流量为 10.8 m³/s，主槽平均流速为 1.34 m/s。

08:00、10:00 和12:00 的水位差分别为 0.43 m、0.41 m 和 0.40 m。两河汇口水面流向保持由 R-BEC 指向 R-HHXG。

巡河记录显示，04:00—14:00 未出现倒灌、闸门临时调度或主槽回流。水温为 23.5—24.0 ℃。

原始记录编号为 HYD-20260815-RB 与 HYD-20260815-RH。
"""),
    "D24": ("D24_lab_batch_0813.md", "8 月 13 日水样实验室批次记录", "laboratory_report", """# D24 8 月 13 日水样实验室批次记录

实验室批次 WQ-20260813-02 于 8 月 13 日 07:20 接收 E17-0813-0505、S-BEC-0813-0600、S-HHXG-0813-1000 和 A03-0813-2300 四份水样。

E17-0813-0505 的 NH3-N 为 9.8 mg/L，TN 为 24.6 mg/L。S-BEC-0813-0600 的 NH3-N 为 0.83 mg/L，TN 为 2.50 mg/L。

S-HHXG-0813-1000 的 NH3-N 为 0.90 mg/L，TN 为 2.65 mg/L。A03-0813-2300 的 NH3-N 为 0.29 mg/L，TN 为 1.58 mg/L。

氨氮加标回收率为 98.1%—102.1%，总氮加标回收率为 97.0%—103.0%，平行样相对偏差为 1.1%—2.8%。

批次复核人于 8 月 13 日 16:40 完成报告签发。
"""),
    "D25": ("D25_lab_batch_0815.md", "8 月 15 日水样实验室批次记录", "laboratory_report", """# D25 8 月 15 日水样实验室批次记录

实验室批次 WQ-20260815-04 于 8 月 15 日 07:10 接收 S-BEC、S-HHXG、O-09 和 A-03 的复测水样。

S-BEC-0815-0600 的 NH3-N 为 0.47 mg/L，TN 为 1.61 mg/L；S-HHXG-0815-0600 的 NH3-N 为 0.82 mg/L，TN 为 2.40 mg/L。

O09-0815-0400 的 NH3-N 为 0.28 mg/L，TN 为 1.34 mg/L；A03-0815-0600 的 NH3-N 为 0.26 mg/L，TN 为 1.49 mg/L。

氨氮加标回收率为 97.8%—102.5%，总氮加标回收率为 96.9%—102.7%，平行样相对偏差为 0.9%—2.4%。

批次复核人于 8 月 15 日 18:50 完成报告签发。
"""),
    "D26": ("D26_meteorology_0813.md", "8 月 13 日园区气象逐时记录", "meteorological_record", """# D26 8 月 13 日园区气象逐时记录

P-01 于 00:00、06:00、12:00、18:00 的累计降雨量均为 0.0 mm。日最高气温为 31.2 ℃，最低气温为 23.1 ℃。

04:00 风向为东南偏东，风速为 1.5 m/s；10:00 风向为东南偏东，风速为 2.2 m/s；16:00 风向为东南，风速为 2.4 m/s。

相对湿度在 58%—84% 之间，未触发短时强降雨、雷暴大风或暴雨泵站联动阈值。

雨量计翻斗累计数为 0，设备通信状态为在线。自动气象数据每 10 分钟上传综合监控平台。

日报编号为 MET-20260813-P01。
"""),
    "D27": ("D27_meteorology_0814.md", "8 月 14 日园区气象逐时记录", "meteorological_record", """# D27 8 月 14 日园区气象逐时记录

P-01 于 00:00、06:00、12:00、18:00 的累计降雨量均为 0.0 mm。日最高气温为 30.6 ℃，最低气温为 23.8 ℃。

04:00 风向为东南偏东，风速为 1.4 m/s；10:00 风向为东南偏东，风速为 2.6 m/s；16:00 风向为东南，风速为 2.1 m/s。

相对湿度在 61%—86% 之间，未触发短时强降雨、雷暴大风或暴雨泵站联动阈值。

雨量计翻斗累计数为 0，设备通信状态为在线。自动气象数据每 10 分钟上传综合监控平台。

日报编号为 MET-20260814-P01。
"""),
    "D28": ("D28_meteorology_0815.md", "8 月 15 日园区气象逐时记录", "meteorological_record", """# D28 8 月 15 日园区气象逐时记录

P-01 于 00:00、06:00、12:00、18:00 的累计降雨量均为 0.0 mm。日最高气温为 29.8 ℃，最低气温为 22.9 ℃。

04:00 风向为东南，风速为 1.1 m/s；10:00 风向为东南偏东，风速为 2.1 m/s；16:00 风向为东南，风速为 1.8 m/s。

相对湿度在 60%—83% 之间，未触发短时强降雨、雷暴大风或暴雨泵站联动阈值。

雨量计翻斗累计数为 0，设备通信状态为在线。自动气象数据每 10 分钟上传综合监控平台。

日报编号为 MET-20260815-P01。
"""),
    "D29": ("D29_p02_0813.md", "8 月 13 日 P-02 雨水系统运行记录", "facility_record", """# D29 8 月 13 日 P-02 雨水系统运行记录

00:00，P-02 截流阀状态为关闭，雨水提升井液位为 0.28 m。控制柜处于自动待机状态。

08:00，雨水提升井液位为 0.35 m，雨水泵未启动。阀门井盖板、通风孔和密封圈外观正常。

16:30，维护人员清理格栅杂物 3.6 kg，清理后井内液位为 0.42 m。未发生雨水外排。

20:00，P-02 截流阀状态为关闭，雨水泵累计运行时间为 0 分钟。液位传感器读数为 0.31 m。

运行单编号为 P02-20260813。
"""),
    "D30": ("D30_p02_0814.md", "8 月 14 日 P-02 雨水系统运行记录", "facility_record", """# D30 8 月 14 日 P-02 雨水系统运行记录

00:00，P-02 截流阀状态为关闭，雨水提升井液位为 0.27 m。控制柜处于自动待机状态。

08:00，雨水提升井液位为 0.33 m，雨水泵未启动。阀门井盖板、通风孔和密封圈外观正常。

10:15，维护人员完成阀门井密封检查，井内无积水外溢。检查后液位为 0.39 m。

20:00，P-02 截流阀状态为关闭，雨水泵累计运行时间为 0 分钟。液位传感器读数为 0.30 m。

运行单编号为 P02-20260814。
"""),
    "D31": ("D31_p02_0815.md", "8 月 15 日 P-02 雨水系统运行记录", "facility_record", """# D31 8 月 15 日 P-02 雨水系统运行记录

00:00，P-02 截流阀状态为关闭，雨水提升井液位为 0.25 m。控制柜处于自动待机状态。

08:00，雨水提升井液位为 0.31 m，雨水泵未启动。阀门井盖板、通风孔和密封圈外观正常。

14:20，维护人员完成液位传感器功能测试，传感器读数为 0.36 m，钢尺复核读数为 0.35 m。

20:00，P-02 截流阀状态为关闭，雨水泵累计运行时间为 0 分钟。液位传感器读数为 0.29 m。

运行单编号为 P02-20260815。
"""),
    "D32": ("D32_event_duty_and_communications.md", "BH-20260814-01 事件值守与信息报送记录", "response_record", """# D32 BH-20260814-01 事件值守与信息报送记录

2026 年 8 月 14 日 06:14，园区环保值班员接收 BH-20260814-01 事件通知。06:18，河道巡查组、实验室值班人员和企业环境管理员在综合调度群确认到岗。

06:28，企业环境管理员报送 E-17 当班运行时段、流量计截图和阀门关闭照片。06:46，实验室值班人员确认 E17-0814-0640 样品接收。

07:18，O-09 巡查照片和湿井液位记录上传；07:42，A-03 沟口照片、流量计截图和灌溉调度单上传。08:25，水文管理所报送 R-BEC 与 R-HHXG 当日流量初值。

12:30，园区环保值班员汇总自动站、人工复核样、排口运行、泵站、农业排水、水文和气象资料，形成事件阶段报告 BH-20260814-01-R1。

8 月 15 日 18:55，复测资料归集完成，事件值守组将 BH-20260814-01 状态更新为“复测完成”。
"""),
})


def make_catalog() -> tuple[dict, dict]:
    classes = [
        ("EnvironmentalEntity", "环境调查实体", None, "任务本体根类"),
        ("SpatialEntity", "空间实体", "EnvironmentalEntity", "河道、断面、设施和地理位置"),
        ("MonitoringEntity", "监测实体", "EnvironmentalEntity", "监测站、观测记录和样品"),
        ("MonitoringStation", "监测断面", "SpatialEntity", "固定水质监测位置"),
        ("Observation", "监测观测", "MonitoringEntity", "带时间和指标值的自动或人工观测"),
        ("WaterSample", "水样", "MonitoringEntity", "具有样品编号的水样"),
        ("CalibrationSample", "质控样", "MonitoringEntity", "标准样和仪器校准样"),
        ("SourceEntity", "排水设施", "SpatialEntity", "可能向水系输送水量的设施"),
        ("DischargeOutlet", "工业排口", "SourceEntity", "生产废水排放控制点"),
        ("PumpStation", "泵站", "SourceEntity", "城市排水提升设施"),
        ("AgriculturalDrain", "农业排水沟", "SourceEntity", "农田排水设施"),
        ("RainwaterOutlet", "雨水排口", "SourceEntity", "园区雨水排放设施"),
        ("RiverReach", "河段", "SpatialEntity", "具有方向和长度的河道单元"),
        ("HydraulicSegment", "水文传播段", "SpatialEntity", "两个控制点之间的水动力计算区段"),
        ("Enterprise", "企业", "EnvironmentalEntity", "拥有并运行生产设施、处理设施和排口的组织"),
        ("OperatingOrganization", "运行管理单位", "EnvironmentalEntity", "负责市政、园区、农业或监测设施运行维护的组织"),
        ("Facility", "企业设施", "EnvironmentalEntity", "调节池、阀门、流量计和工艺单元"),
        ("Valve", "阀门", "Facility", "控制排放或工艺水流的阀门设备"),
        ("FlowMeter", "流量计", "Facility", "记录管线瞬时或累计流量的计量设备"),
        ("AutomaticSampler", "自动留样器", "Facility", "按设定条件采集管线混合水样的设备"),
        ("SourceDocument", "来源文档", "EnvironmentalEntity", "可追溯的业务资料"),
        ("RecordStatement", "原始记录条目", "EnvironmentalEntity", "文档中可独立检索和引用的记录行或数据行"),
        ("RecordIdentifier", "业务记录标识", "EnvironmentalEntity", "批次、工单、设备、照片或报告编号"),
        ("ResponseAction", "处置动作", "EnvironmentalEntity", "告警、关阀、检查和复测动作"),
        ("Threshold", "评价阈值", "EnvironmentalEntity", "预警和恢复判定条件"),
        ("EnvironmentalIndicator", "环境指标", "EnvironmentalEntity", "氨氮、总氮、溶解氧和叶绿素 a"),
        ("ValueEntity", "值实体", "EnvironmentalEntity", "状态、时间和数值的字面量类型"),
        ("NumericValue", "数值", "ValueEntity", "带单位数值"),
        ("TimeInstant", "时间点", "ValueEntity", "标准时间点"),
        ("BooleanValue", "布尔值", "ValueEntity", "真值状态"),
        ("TravelTime", "传播时间", "ValueEntity", "带上下界的传播时间区间"),
    ]
    atomic = [{"id": cid, "label": label, "parent": parent, "description": desc} for cid, label, parent, desc in classes]
    defined = [
        {"id": "AbnormalMonitoringStation", "label": "异常监测断面", "definition": "MonitoringStation 且存在 NH3-N 大于 2.0 mg/L 或高于前 24 小时中位值三倍的 Observation"},
        {"id": "HighLoadDischarge", "label": "高负荷排放事件", "definition": "DischargeOutlet 具有排放开始时间、排放结束时间、排放流量和排口混合样检测值"},
        {"id": "HydraulicTravelWindow", "label": "水文传播窗口", "definition": "由排放开始时间和连续 HydraulicSegment 的传播时间区间累加得到"},
        {"id": "RecoveryAssessment", "label": "恢复判定", "definition": "DO 不低于 4.0 mg/L 且后续两个自动监测周期不低于 4.0 mg/L"},
    ]
    relations = [
        ("observedAtStation", "观测所属断面", ["Observation"], ["MonitoringStation"]),
        ("sampleOf", "采样对象", ["WaterSample"], ["EnvironmentalEntity"]),
        ("dischargesTo", "排入河段", ["SourceEntity"], ["RiverReach"]),
        ("upstreamOf", "位于上游", ["SpatialEntity"], ["SpatialEntity"]),
        ("flowsInto", "流入", ["RiverReach"], ["RiverReach"]),
        ("locatedOn", "位于河段", ["SpatialEntity"], ["RiverReach"]),
        ("hasFacility", "包含设施", ["EnvironmentalEntity"], ["Facility", "SourceEntity"]),
        ("belongsToEnterprise", "所属企业", ["Facility", "SourceEntity"], ["Enterprise"]),
        ("routesTo", "出水去向", ["Facility"], ["Facility", "SourceEntity"]),
        ("controlsDischarge", "控制排放", ["Valve"], ["DischargeOutlet"]),
        ("measuresFlowOf", "计量流量", ["FlowMeter"], ["DischargeOutlet"]),
        ("collectsSampleFrom", "采集水样", ["AutomaticSampler"], ["DischargeOutlet"]),
        ("hasRecord", "包含记录条目", ["SourceDocument"], ["RecordStatement"]),
        ("mentions", "提及对象", ["RecordStatement"], ["EnvironmentalEntity"]),
        ("concernsStation", "关联断面", ["ResponseAction"], ["MonitoringStation"]),
        ("usesIndicator", "使用指标", ["Threshold"], ["EnvironmentalIndicator"]),
        ("hasSegment", "包含传播段", ["RiverReach"], ["HydraulicSegment"]),
        ("segmentStartsAt", "传播段起点", ["HydraulicSegment"], ["SpatialEntity"]),
        ("segmentEndsAt", "传播段终点", ["HydraulicSegment"], ["SpatialEntity"]),
        ("operatedBy", "运维单位", ["EnvironmentalEntity"], ["EnvironmentalEntity"]),
    ]
    rel_specs = [{"id": rid, "label": label, "domain": domain, "range": range_, "literal": False, "constraint": ""} for rid, label, domain, range_ in relations]
    attrs = [
        ("observedAt", "观测时间", ["Observation", "WaterSample"], "dateTime", ""),
        ("observedNH3N", "观测氨氮", ["Observation"], "decimal", "mg/L"),
        ("observedTN", "观测总氮", ["Observation"], "decimal", "mg/L"),
        ("observedDO", "观测溶解氧", ["Observation"], "decimal", "mg/L"),
        ("observedChlorophyllA", "观测叶绿素 a", ["Observation"], "decimal", "μg/L"),
        ("dischargeStartedAt", "排放开始时间", ["DischargeOutlet"], "dateTime", ""),
        ("dischargeEndedAt", "排放结束时间", ["DischargeOutlet"], "dateTime", ""),
        ("dischargeFlow", "排放流量", ["DischargeOutlet"], "decimal", "m³/h"),
        ("dischargeNH3N", "排口氨氮", ["WaterSample", "DischargeOutlet"], "decimal", "mg/L"),
        ("dischargeTN", "排口总氮", ["WaterSample", "DischargeOutlet"], "decimal", "mg/L"),
        ("sampleNH3N", "样品氨氮", ["WaterSample"], "decimal", "mg/L"),
        ("sampleTN", "样品总氮", ["WaterSample"], "decimal", "mg/L"),
        ("conductivity", "电导率", ["WaterSample", "Observation"], "decimal", "mS/cm"),
        ("chloride", "氯离子", ["WaterSample", "Observation"], "bounded_decimal", "mg/L"),
        ("sampleType", "样品类别", ["WaterSample"], "string", ""),
        ("sampleIdentifier", "样品编号", ["WaterSample"], "string", ""),
        ("operationStartedAt", "运行开始时间", ["SourceEntity"], "dateTime", ""),
        ("operationEndedAt", "运行结束时间", ["SourceEntity"], "dateTime", ""),
        ("pumpState", "泵站状态", ["PumpStation"], "string", ""),
        ("flowDuringWindow", "窗口流量", ["SourceEntity"], "decimal", "m³/h"),
        ("irrigationState", "灌溉状态", ["AgriculturalDrain"], "string", ""),
        ("meanFlow", "河段平均流量", ["RiverReach", "HydraulicSegment"], "decimal", "m³/s"),
        ("meanVelocity", "河段平均流速", ["RiverReach", "HydraulicSegment"], "decimal", "m/s"),
        ("reachLength", "河段长度", ["RiverReach"], "decimal", "km"),
        ("riverKilometer", "河道里程", ["SpatialEntity"], "decimal", "km"),
        ("segmentLength", "传播段长度", ["HydraulicSegment"], "decimal", "km"),
        ("travelTimeTo", "传播至控制点时间", ["SpatialEntity"], "duration_interval", "min"),
        ("gateState", "闸门状态", ["RiverReach"], "string", ""),
        ("hasBackflow", "倒灌状态", ["RiverReach"], "boolean", ""),
        ("rainfallDuringWindow", "时段降雨量", ["EnvironmentalEntity"], "decimal", "mm"),
        ("waterTemperatureMin", "最低水温", ["RiverReach"], "decimal", "℃"),
        ("waterTemperatureMax", "最高水温", ["RiverReach"], "decimal", "℃"),
        ("alertType", "异常提示类型", ["ResponseAction"], "string", ""),
        ("actionAt", "动作时间", ["ResponseAction"], "dateTime", ""),
        ("actionStatus", "动作状态", ["ResponseAction"], "string", ""),
        ("thresholdValue", "阈值数值", ["Threshold"], "decimal", "mg/L"),
        ("comparisonOperator", "比较符", ["Threshold"], "string", ""),
        ("requiredDurationHours", "持续时间要求", ["Threshold"], "integer", "h"),
        ("requiredConsecutiveReadings", "连续监测次数", ["Threshold"], "integer", ""),
        ("equipmentStatus", "设备状态", ["EnvironmentalEntity"], "string", ""),
        ("calibrationRecovery", "校准回收率", ["CalibrationSample"], "decimal", "%"),
        ("documentTitle", "文档标题", ["SourceDocument"], "string", ""),
        ("documentType", "文档类别", ["SourceDocument"], "string", ""),
        ("recordText", "原始记录文本", ["RecordStatement"], "string", ""),
        ("recordLine", "记录行号", ["RecordStatement"], "integer", ""),
        ("recordKind", "记录类型", ["RecordStatement"], "string", ""),
    ]
    attr_specs = []
    for aid, label, domain, datatype, unit in attrs:
        range_ = ["TimeInstant"] if datatype == "dateTime" else ["BooleanValue"] if datatype == "boolean" else ["TravelTime"] if datatype == "duration_interval" else ["NumericValue"] if datatype in {"decimal", "integer", "bounded_decimal"} else ["ValueEntity"]
        attr_specs.append({"id": aid, "label": label, "domain": domain, "range": range_, "datatype": datatype, "unit": unit, "literal": True})
    catalog = {
        "version": VERSION,
        "atomic_classes": atomic,
        "defined_classes": defined,
        "relations": rel_specs,
        "attributes": attr_specs,
        "candidate_relations": [],
        "constraints": [
            {"id": "C1", "label": "监测单位一致性", "expression": "同一指标比较前单位必须一致"},
            {"id": "C2", "label": "传播时间条件", "expression": "travelTimeTo 仅适用于记录日期、河段流速和闸门状态一致的水文条件"},
            {"id": "C3", "label": "空间方向", "expression": "源项到断面的路径必须沿河道下游方向连接"},
            {"id": "C4", "label": "恢复判定", "expression": "DO >= 4.0 mg/L 且后续两个周期 DO >= 4.0 mg/L"},
            {"id": "C5", "label": "样品身份", "expression": "样品编号、采样时间和采样对象共同唯一标识水样"},
        ],
        "vocabulary_entries": [
            {"canonical": "NH3-N", "aliases": ["氨氮", "氨态氮"], "mapped_attribute": "observedNH3N"},
            {"canonical": "TN", "aliases": ["总氮"], "mapped_attribute": "observedTN"},
            {"canonical": "DO", "aliases": ["溶解氧"], "mapped_attribute": "observedDO"},
            {"canonical": "Chl-a", "aliases": ["叶绿素 a", "叶绿素a"], "mapped_attribute": "observedChlorophyllA"},
            {"canonical": "E-17", "aliases": ["末端调节池排口", "精细化工排口"], "mapped_class": "DischargeOutlet"},
            {"canonical": "O-09", "aliases": ["老城区泵站", "O09 泵站"], "mapped_class": "PumpStation"},
            {"canonical": "A-03", "aliases": ["3 号田尾水沟", "农业排水沟"], "mapped_class": "AgriculturalDrain"},
        ],
    }
    # The published demonstration corpus is English-first.  IDs remain stable
    # so existing executable paths and database joins do not change, while
    # every user-facing ontology label, definition, vocabulary entry, and
    # constraint is directly usable in the English interface.
    english_classes = {
        "EnvironmentalEntity": ("Environmental investigation entity", "Root class for the task ontology"),
        "SpatialEntity": ("Spatial entity", "River reaches, monitoring stations, facilities, and mapped locations"),
        "MonitoringEntity": ("Monitoring entity", "Monitoring stations, observations, and samples"),
        "MonitoringStation": ("Monitoring station", "Fixed water-quality monitoring location"),
        "Observation": ("Observation", "Automatic or manual observation with a time and indicator value"),
        "WaterSample": ("Water sample", "Water sample identified by a sample code"),
        "CalibrationSample": ("Quality-control sample", "Reference sample or instrument calibration sample"),
        "SourceEntity": ("Water-discharge facility", "Facility capable of conveying water into a water system"),
        "DischargeOutlet": ("Industrial discharge outlet", "Controlled production-wastewater discharge point"),
        "PumpStation": ("Pump station", "Municipal drainage lifting facility"),
        "AgriculturalDrain": ("Agricultural drain", "Agricultural drainage facility"),
        "RainwaterOutlet": ("Stormwater outlet", "Industrial-park stormwater discharge facility"),
        "RiverReach": ("River reach", "Directed river unit with a length"),
        "HydraulicSegment": ("Hydraulic travel segment", "Hydrodynamic segment between two control points"),
        "Enterprise": ("Enterprise", "Organization owning and operating production facilities, treatment facilities, and outlets"),
        "OperatingOrganization": ("Operating organization", "Organization responsible for municipal, park, agricultural, or monitoring operations"),
        "Facility": ("Facility", "Equalization basins, valves, flow meters, and process units"),
        "Valve": ("Valve", "Device controlling discharge or process-water flow"),
        "FlowMeter": ("Flow meter", "Device measuring instantaneous or cumulative pipeline flow"),
        "AutomaticSampler": ("Automatic sampler", "Device collecting a mixed pipeline sample under configured conditions"),
        "SourceDocument": ("Source document", "Traceable operational material"),
        "RecordStatement": ("Record statement", "Independently searchable and citable record line or data row"),
        "RecordIdentifier": ("Operational record identifier", "Batch, work order, equipment, photograph, or report identifier"),
        "ResponseAction": ("Response action", "Alert, valve closure, inspection, or follow-up action"),
        "Threshold": ("Evaluation threshold", "Alert and recovery decision condition"),
        "EnvironmentalIndicator": ("Environmental indicator", "NH3-N, TN, DO, and chlorophyll-a"),
        "ValueEntity": ("Value entity", "Literal state, time, and numeric-value types"),
        "NumericValue": ("Numeric value", "Numeric value with a unit"),
        "TimeInstant": ("Time instant", "Standardized time point"),
        "BooleanValue": ("Boolean value", "Boolean state"),
        "TravelTime": ("Travel time", "Travel-time interval with lower and upper bounds"),
    }
    relation_labels = {
        "observedAtStation": "Observed at station", "sampleOf": "Sample of", "dischargesTo": "Discharges to reach",
        "upstreamOf": "Located upstream of", "flowsInto": "Flows into", "locatedOn": "Located on reach",
        "hasFacility": "Has facility", "belongsToEnterprise": "Belongs to enterprise", "routesTo": "Routes to",
        "controlsDischarge": "Controls discharge", "measuresFlowOf": "Measures flow of", "collectsSampleFrom": "Collects sample from",
        "hasRecord": "Has record", "mentions": "Mentions", "concernsStation": "Concerns station",
        "usesIndicator": "Uses indicator", "hasSegment": "Has travel segment", "segmentStartsAt": "Segment starts at",
        "segmentEndsAt": "Segment ends at", "operatedBy": "Operated by",
        "observedAt": "Observation time", "observedNH3N": "Observed NH3-N", "observedTN": "Observed TN",
        "observedDO": "Observed DO", "observedChlorophyllA": "Observed chlorophyll-a",
        "dischargeStartedAt": "Discharge start time", "dischargeEndedAt": "Discharge end time", "dischargeFlow": "Discharge flow",
        "dischargeNH3N": "Outlet NH3-N", "dischargeTN": "Outlet TN", "sampleNH3N": "Sample NH3-N", "sampleTN": "Sample TN",
        "conductivity": "Conductivity", "chloride": "Chloride", "sampleType": "Sample type", "sampleIdentifier": "Sample identifier",
        "operationStartedAt": "Operation start time", "operationEndedAt": "Operation end time", "pumpState": "Pump state",
        "flowDuringWindow": "Flow during window", "irrigationState": "Irrigation state", "meanFlow": "Mean reach flow",
        "meanVelocity": "Mean reach velocity", "reachLength": "Reach length", "riverKilometer": "River kilometer",
        "segmentLength": "Segment length", "travelTimeTo": "Travel time to control point", "gateState": "Gate state",
        "hasBackflow": "Backflow state", "rainfallDuringWindow": "Rainfall during window", "waterTemperatureMin": "Minimum water temperature",
        "waterTemperatureMax": "Maximum water temperature", "alertType": "Alert type", "actionAt": "Action time",
        "actionStatus": "Action status", "thresholdValue": "Threshold value", "comparisonOperator": "Comparison operator",
        "requiredDurationHours": "Required duration", "requiredConsecutiveReadings": "Required consecutive readings",
        "equipmentStatus": "Equipment status", "calibrationRecovery": "Calibration recovery", "documentTitle": "Document title",
        "documentType": "Document type", "recordText": "Record text", "recordLine": "Record line", "recordKind": "Record kind",
    }
    for item in catalog["atomic_classes"]:
        item["label"], item["description"] = english_classes[item["id"]]
    for item in catalog["relations"] + catalog["attributes"]:
        item["label"] = relation_labels[item["id"]]
    catalog["defined_classes"] = [
        {"id": "AbnormalMonitoringStation", "label": "Abnormal monitoring station", "definition": "MonitoringStation with an Observation where NH3-N exceeds 2.0 mg/L or three times the prior-24-hour median"},
        {"id": "HighLoadDischarge", "label": "High-load discharge event", "definition": "DischargeOutlet with a discharge start time, discharge end time, discharge flow, and outlet mixed-sample results"},
        {"id": "HydraulicTravelWindow", "label": "Hydraulic travel window", "definition": "Calculated by adding the travel-time intervals of consecutive HydraulicSegments to the discharge start time"},
        {"id": "RecoveryAssessment", "label": "Recovery assessment", "definition": "DO is at least 4.0 mg/L and remains at least 4.0 mg/L for two subsequent automatic-monitoring cycles"},
    ]
    catalog["constraints"] = [
        {"id": "C1", "label": "Measurement-unit consistency", "expression": "Units must match before values for the same indicator are compared"},
        {"id": "C2", "label": "Travel-time applicability", "expression": "travelTimeTo applies only when the recorded date, reach velocity, and gate condition match the hydraulic conditions"},
        {"id": "C3", "label": "Spatial direction", "expression": "A source-to-station path must follow the downstream river direction"},
        {"id": "C4", "label": "Recovery rule", "expression": "DO >= 4.0 mg/L and DO >= 4.0 mg/L for the next two cycles"},
        {"id": "C5", "label": "Sample identity", "expression": "Sample ID, collection time, and sampled object jointly identify a water sample"},
    ]
    catalog["vocabulary_entries"] = [
        {"canonical": "NH3-N", "aliases": ["ammonia nitrogen", "ammonia", "NH3-N"], "mapped_attribute": "observedNH3N"},
        {"canonical": "TN", "aliases": ["total nitrogen", "TN"], "mapped_attribute": "observedTN"},
        {"canonical": "DO", "aliases": ["dissolved oxygen", "DO"], "mapped_attribute": "observedDO"},
        {"canonical": "Chl-a", "aliases": ["chlorophyll-a", "chlorophyll a", "Chl-a"], "mapped_attribute": "observedChlorophyllA"},
        {"canonical": "E-17", "aliases": ["E-17", "terminal equalization-basin outlet"], "mapped_class": "DischargeOutlet"},
        {"canonical": "O-09", "aliases": ["O-09", "Old Town pump station"], "mapped_class": "PumpStation"},
        {"canonical": "A-03", "aliases": ["A-03", "Field 3 tailwater drain"], "mapped_class": "AgriculturalDrain"},
    ]
    schema = {
        "version": VERSION,
        "classes": {item["id"]: {key: value for key, value in item.items() if key != "id"} for item in atomic},
        "relations": {item["id"]: {key: value for key, value in item.items() if key != "id"} for item in rel_specs + attr_specs},
        "vocabulary_entries": catalog["vocabulary_entries"],
        "constraints": catalog["constraints"],
        "query_concepts": {
            "Source attribution": ["dischargesTo", "upstreamOf", "travelTimeTo", "dischargeStartedAt", "observedNH3N"],
            "River network and location": ["locatedOn", "flowsInto", "upstreamOf", "riverKilometer", "reachLength"],
            "Hydraulic travel": ["meanFlow", "meanVelocity", "segmentLength", "travelTimeTo", "gateState"],
            "Water-quality trends": ["observedNH3N", "observedTN", "observedDO", "observedChlorophyllA"],
            "Facility operations": ["operationStartedAt", "operationEndedAt", "pumpState", "flowDuringWindow"],
            "Recovery assessment": ["thresholdValue", "requiredConsecutiveReadings", "observedDO"],
        },
    }
    return catalog, schema


def make_monitoring_text_english() -> str:
    rows = ["| Date / time | S-UP1 | S-BEC | S-HHXG | S-BEI | S-BAY | S-WEST |", "|---|---|---|---|---|---|---|"]
    for date in DATES:
        for time in TIMES:
            cells = [f"{date} {time}"]
            for station in STATIONS:
                cells.append("/".join(f"{value:g}" for value in MONITORING[date][station][time]))
            rows.append("| " + " | ".join(cells) + " |")
    return "\n\n".join([
        "# D1 Three-day continuous automatic water-quality monitoring ledger for the Binhe catchment",
        "The six fixed stations S-UP1, S-BEC, S-HHXG, S-BEI, S-BAY, and S-WEST recorded NH3-N, TN, and DO between 13 and 15 August 2026. The ledger retains ten two-hour archival points per day; each displayed value is the mean of valid measurements collected during the preceding 30 minutes.",
        "Each table cell is shown as NH3-N / TN / DO in mg/L. The same timestamps are retained for all six stations so cross-station comparisons use a common automated-monitoring schedule.",
        "\n".join(rows),
        "At 06:12 on 14 August, S-BEC issued an NH3-N alert. At 10:00 on the same day, S-HHXG recorded its daily NH3-N maximum. The 15 August series documents the subsequent recovery pattern at all stations.",
        "S-BAY also collected a chlorophyll-a sample at 06:00 on 14 August, with a result of 4.1 μg/L. Chlorophyll-a is retained in the ecological follow-up record rather than in the routine two-hour online ledger.",
    ])


def english_published_documents() -> dict[str, tuple[str, str, str, str]]:
    """English source documents served by the demonstration database.

    The underlying identifiers and measurements are deliberately identical to
    the executable fact layer.  These documents are written as operational
    records, not as descriptions of the graph or extraction process.
    """
    return {
        "D1": ("D1_auto_monitoring_ledger.md", "Three-day continuous automatic water-quality monitoring ledger for the Binhe catchment", "monitoring_ledger", make_monitoring_text_english()),
        "D2": ("D2_e17_outlet_log.md", "E-17 outlet operation and retained-sample log", "environmental_record", """# D2 E-17 outlet operation and retained-sample log

E-17 is installed on the 450 m³ terminal equalization-basin outlet line at Binhe Fine Chemicals Co., Ltd. The line is equipped with electromagnetic flow meter FT-17, pneumatic isolation valve XV-17, and automatic sampler AS-17; the external discharge pipe enters the right bank of R-BEC.

On 13 August 2026, after B-4 batch equipment cleaning, XV-17 was open from 04:50 to 05:30 and the average outlet flow was 2,500 m³/h. Mixed sample E17-0813-0505 recorded NH3-N of 9.8 mg/L and TN of 24.6 mg/L.

On 14 August 2026, high-salinity cleaning wastewater from the B-4 batch entered the terminal equalization basin from 01:40 to 04:50. XV-17 was open from 05:20 to 06:25 at an average flow of 4,200 m³/h. Mixed sample E17-0814-0520 recorded NH3-N 19.954 mg/L, TN 42.812 mg/L, conductivity 13.84 mS/cm, and chloride 1,108.4 mg/L.

On 15 August, XV-17 remained closed and stored basin water was returned to the in-plant treatment system. The 08:00 process-control sample E17-0815-T01 recorded NH3-N 8.7 mg/L, TN 21.4 mg/L, conductivity 6.2 mS/cm, and chloride 486 mg/L.

The valve-close confirmation sample E17-0814-0640 was collected at 06:40 on 14 August. It recorded NH3-N 18.7 mg/L, TN 40.1 mg/L, conductivity 13.55 mS/cm, and chloride 1,084 mg/L during the post-closure outlet-pipe drain-down check."""),
        "D3": ("D3_o09_pump_log.md", "O-09 pump-station operation, level, and sample log", "environmental_record", """# D3 O-09 pump-station operation, level, and sample log

O-09 is operated by the Old Town Drainage Management Office at the end of the Old Town interception branch. Its wet well has an effective volume of 96 m³ and contains two 55 kW submersible pumps. P-1 is the duty pump and P-2 is standby; automatic start occurs at 2.40 m and stop occurs at 0.95 m. The pressure main enters R-HHXG at the left-bank confluence.

On 13 August, P-1 ran eight normal duty cycles, each pumping 46–53 m³/h. Sample O09-0813-0350 at 03:50 recorded NH3-N 0.30 mg/L, TN 1.39 mg/L, and conductivity 0.6 mS/cm.

On 14 August, P-1 ran from 04:18–04:46, 05:32–05:58, 07:03–07:31, 09:46–10:14, 12:38–13:06, and 16:15–16:44 at 47–54 m³/h. Samples O09-0814-0350 and O09-0814-0720 recorded NH3-N of 0.31 and 0.29 mg/L, TN of 1.42 and 1.36 mg/L, conductivity 0.6 mS/cm, and chloride below 90 mg/L.

On 15 August, P-1 ran automatically nine times for a total of 3 h 54 min and pumped 196 m³. Samples at 04:00 and 12:00 recorded NH3-N of 0.28 and 0.27 mg/L and TN of 1.34 and 1.31 mg/L.

At 07:10 on 14 August, the field team recorded a wet-well level of 1.18 m. P-1 was idle and available, P-2 was serviceable, the screen was clear, and the overflow outlet and valve chamber showed no overflow trace."""),
        "D4": ("D4_a03_irrigation_drain.md", "A-03 irrigation-drain operation and water-sample log", "environmental_record", """# D4 A-03 irrigation-drain operation and water-sample log

A-03 is the tailwater drain for Field 3 and is operated by the Agricultural Water Management Station. The drain enters a branch channel 0.60 km upstream of S-UP1. Ultrasonic flow meter Q-A03 is installed at the drain mouth and irrigation valves are operated to the field schedule.

On 13 August, Field 3 irrigation started at 21:30 and field supply stopped at 22:50. Tailwater ran from 22:05 to 00:15 at a maximum flow of 0.038 m³/s. Sample A03-0813-2300 recorded NH3-N 0.29 mg/L and TN 1.58 mg/L.

On 14 August, Field 3 was irrigated from 04:40 to 06:10 and tailwater ran from 05:00 to 07:40 at an average flow of 0.031 m³/s. Samples A03-0814-0540 and A03-0814-0940 recorded NH3-N of 0.27 and 0.25 mg/L, TN of 1.51 and 1.46 mg/L, conductivity 0.4 mS/cm, and chloride below 75 mg/L.

On 15 August, Field 3 was irrigated from 05:20 to 06:40 and tailwater ran from 05:45 to 07:30 at an average flow of 0.028 m³/s. Samples at 06:00 and 10:00 recorded NH3-N of 0.26 and 0.24 mg/L and TN of 1.49 and 1.43 mg/L.

At 07:35 on 14 August, mouth flow was 0.006 m³/s and the water-management station recorded the end of the irrigation return. The A-03 outlet has no industrial connection point."""),
        "D5": ("D5_spatial_survey.md", "Binhe catchment river network, facility location, and chainage survey", "spatial_registry", """# D5 Binhe catchment river network, facility location, and chainage survey

R-BEC is 12.4 km from the upstream diversion gate to its confluence with R-HHXG. Chainage is referenced to the confluence at 0.0 km and increases upstream: the A-03 branch enters at 12.4 km, S-UP1 is at 11.8 km, E-17 at 9.6 km, P-02 at 7.4 km, and S-BEC at 6.0 km.

The along-channel distance from E-17 to S-BEC is 3.6 km. The E-17 outlet centerline is 1.8 m from the normal-water-level shoreline. P-02 is 2.2 km downstream of E-17; P-02 belongs to the industrial-park stormwater system while E-17 belongs to the production-wastewater system.

R-HHXG is 15.1 km from the R-BEC confluence to the downstream control gate. The O-09 inflow enters 6.7 km downstream of the confluence and S-HHXG is 14.7 km downstream. The along-channel distance from S-BEC to S-HHXG is 20.7 km: 6.0 km on R-BEC and 14.7 km on R-HHXG.

S-BEI is at chainage 4.2 km on the North Suburban Tributary R-BEI, which flows to the northern flood-storage pond. S-BAY is on the R-BAY tidal monitoring reach, 18.6 km in a straight line from the R-HHXG control gate. S-WEST is on R-WEST, which enters the western detention lake and then the irrigation-and-drainage canal system.

The industrial-park underground utility survey places the P-02 valve chamber 186 m from the E-17 valve chamber, with no connecting pipe between them. The O-09 pressure main, A-03 branch channel, and E-17 external discharge pipe enter separate drainage units."""),
        "D6": ("D6_hydrology_segments.md", "Binhe hydraulic operations, flow, and segment travel-time record", "hydrology_record", """# D6 Binhe hydraulic operations, flow, and segment travel-time record

On 13 August, 04:00–14:00 mean flow and mean velocity were 9.6 m³/s and 1.28 m/s in R-BEC, and 10.9 m³/s and 1.37 m/s in R-HHXG. Both control gates remained at normal opening with no backflow. Travel times were 75–92 min from S-UP1 to S-BEC, 36–47 min from E-17 to S-BEC, 76–90 min from S-BEC to the O-09 confluence, 148–170 min from that confluence to S-HHXG, and 224–260 min from S-BEC to S-HHXG.

On 14 August, 04:00–14:00 mean flow and mean velocity were 9.8 m³/s and 1.33 m/s in R-BEC, and 11.2 m³/s and 1.45 m/s in R-HHXG. Both control gates remained at normal opening with no backflow, and water temperature was 24.1–24.8 °C. Travel times were 70–86 min from S-UP1 to S-BEC, 35–45 min from E-17 to S-BEC, 72–84 min from S-BEC to the O-09 confluence, 148–166 min from that confluence to S-HHXG, and 220–250 min from S-BEC to S-HHXG.

On 15 August, 04:00–14:00 mean flow and mean velocity were 9.4 m³/s and 1.22 m/s in R-BEC, and 10.8 m³/s and 1.34 m/s in R-HHXG. Both control gates remained at normal opening with no backflow. Travel times were 80–98 min from S-UP1 to S-BEC, 38–50 min from E-17 to S-BEC, 80–96 min from S-BEC to the O-09 confluence, 150–175 min from that confluence to S-HHXG, and 230–271 min from S-BEC to S-HHXG.

The River Management Office checked ADCP transects on all three dates. Segment travel times use the recorded station spacing, main-channel velocity, and confluence-zone mixing velocity for the same day."""),
        "D7": ("D7_laboratory_analysis.md", "14 August water-sample laboratory analysis report", "laboratory_report", """# D7 14 August water-sample laboratory analysis report

Laboratory batch WQ-20260814-03 covered the E-17 mixed outlet sample and post-closure confirmation sample, river verification samples from S-BEC and S-HHXG, an O-09 pump-station sample, and an A-03 drain sample. Samples were received from 07:25 to 11:10 and transferred under 4 °C refrigeration.

E17-0814-0520 recorded NH3-N 19.954 mg/L, TN 42.812 mg/L, conductivity 13.84 mS/cm, and chloride 1,108.4 mg/L. E17-0814-0640 recorded NH3-N 18.7 mg/L, TN 40.1 mg/L, conductivity 13.55 mS/cm, and chloride 1,084 mg/L.

S-BEC-0814-0600 recorded NH3-N 2.86 mg/L, TN 6.70 mg/L, conductivity 2.0 mS/cm, and chloride 176 mg/L. S-HHXG-0814-1000 recorded NH3-N 3.08 mg/L, TN 6.25 mg/L, conductivity 1.9 mS/cm, and chloride 171 mg/L. O09-0814-0350 recorded NH3-N 0.31 mg/L and TN 1.42 mg/L; A03-0814-0540 recorded NH3-N 0.27 mg/L and TN 1.51 mg/L.

Methods were WQ-NH3-02 for NH3-N, WQ-TN-04 for TN, WQ-CL-01 for chloride, and WQ-EC-03 for conductivity. Batch blanks were below method detection limits; NH3-N spike recovery was 97.2%–102.8%, TN spike recovery was 96.5%–103.4%, and duplicate relative deviation was 0.8%–2.6%.

Background sample S-BEC-0814-0200 recorded NH3-N 0.55 mg/L, TN 1.82 mg/L, conductivity 0.4 mS/cm, and chloride 50 mg/L. It was analyzed for conductivity and chloride in the same batch as E17-0814-0520."""),
        "D8": ("D8_incident_response.md", "14 August 2026 Binhe water-quality anomaly response record", "response_record", """# D8 14 August 2026 Binhe water-quality anomaly response record

At 06:12, the S-BEC automatic station issued an NH3-N alert and the event was registered as BH-20260814-01. The duty platform notified the industrial-park environmental officer, river-inspection team, and laboratory duty staff.

At 06:25, the enterprise environmental officer closed the E-17 pneumatic isolation valve XV-17, locked the manual-bypass position, and stopped external discharge from the terminal equalization basin. At 06:32, the B-4 workshop stopped transferring cleaning wastewater to the basin; at 06:40 the E17-0814-0640 confirmation sample was collected.

At 07:10, the inspection team completed the O-09 site check; at 07:35 it completed the A-03 drain-mouth check. The two checks retained equipment state, drain-mouth or wet-well level, photographs, and coordinate records.

At 08:10, 12:10, and 18:10, inspectors collected verification samples at S-BEC and S-HHXG. Automatic stations continued to upload the two stations' data at 08:00, 10:00, 12:00, 14:00, 16:00, 18:00, and 20:00.

At 00:30 on 15 August, the enterprise completed the E-17 valve seal, FT-17 flow-meter sealing, and equalization-basin level check. The event then entered a 24-hour follow-up monitoring stage."""),
        "D9": ("D9_water_quality_thresholds.md", "Binhe water-environment alert and recovery criteria", "policy_document", """# D9 Binhe water-environment alert and recovery criteria

The platform issues an NH3-N anomaly alert when NH3-N is more than three times the station's prior-24-hour median or exceeds 2.0 mg/L. Each alert records station, time, indicator value, and trigger condition.

A dissolved-oxygen warning is registered when DO is below 4.0 mg/L for two consecutive automatic-monitoring cycles. Severe low dissolved oxygen is registered when DO is below 3.0 mg/L.

An algal-bloom risk is registered when chlorophyll-a exceeds 30 μg/L for at least 72 hours. Each chlorophyll-a result retains sampling time, station, and measured value.

Recovery is determined when DO has returned to at least 4.0 mg/L and remains at or above 4.0 mg/L for the next two automatic-monitoring cycles. The recovery record retains both automatic-station data and verification samples.

These criteria apply to Binhe automatic stations, manual verification samples, and continuous follow-up monitoring after an incident response."""),
        "D10": ("D10_ecological_followup.md", "Post-response ecological follow-up and field-inspection record", "environmental_record", """# D10 Post-response ecological follow-up and field-inspection record

At 12:20, 14:20, 16:20, and 18:20 on 14 August 2026, S-HHXG field inspectors checked the water surface, bank, and shoal. Each inspection recorded normal water color, no fish mortality, and no visible algal accumulation.

At S-HHXG on 14 August, automatic-station DO was 4.0 mg/L at 16:00, 4.2 mg/L at 18:00, and 4.4 mg/L at 20:00. At 02:00, 04:00, and 06:00 on 15 August, DO was 4.5, 4.7, and 4.8 mg/L.

At 06:00 on 14 August, S-BAY chlorophyll-a was 4.1 μg/L. At 18:20, the S-HHXG chlorophyll-a verification sample was 12.4 μg/L and was analyzed in laboratory batch WQ-20260814-05.

At 10:20 on 15 August, the S-HHXG field check found no surface oil film, no persistent floating foam, and no newly observed outfall on the bank. Photographs were retained as HHXG-0815-1020-01 through HHXG-0815-1020-04.

At 18:20 on 15 August, S-BEC and S-HHXG completed the final manual verification sampling round and samples were submitted to laboratory batch WQ-20260815-04."""),
        "D11": ("D11_meteorology_rainfall.md", "P-01 industrial-park weather-station and rainfall record", "meteorological_record", """# D11 P-01 industrial-park weather-station and rainfall record

P-01 is located on the roof of the Binhe Industrial Park administration building and is operated by the Park Integrated Monitoring Platform. It is 0.9 km from E-17 and 2.6 km from the A-03 drain mouth. The station records rainfall, air temperature, wind direction, and wind speed; rain-gauge resolution is 0.2 mm.

From 20:00 on 13 August through 24:00 on 14 August, hourly cumulative rainfall was 0.0 mm. Between 04:00 and 12:00 on 14 August, air temperature was 23.8–26.1 °C, wind was east-southeast, and mean wind speed was 1.4–2.6 m/s.

From 00:00 through 24:00 on 15 August, hourly cumulative rainfall was 0.0 mm. Between 04:00 and 12:00, air temperature was 22.9–25.4 °C and mean wind speed was 1.1–2.1 m/s.

P-01 data are archived by the Park Integrated Monitoring Platform every ten minutes. The station status log for 13–15 August recorded normal operation and no rain-gauge maintenance interval."""),
        "D12": ("D12_instrument_calibration.md", "14 August monitoring and laboratory calibration record", "quality_control_record", """# D12 14 August monitoring and laboratory calibration record

At 00:20 on 14 August, laboratory quality-control batch D12-CAL-0814 was established. The NH3-N reference-sample recovery was 98.6%, TN reference-sample recovery was 101.2%, and dissolved-oxygen probe membrane-cap response time was 21 seconds.

At 01:05, the S-BEC automatic station completed zero and span checks. The instrument recorded an NH3-N zero response of 0.01 mg/L and a 2.00 mg/L span response of 1.98 mg/L.

At 01:35, the S-HHXG automatic station completed zero and span checks. The instrument recorded an NH3-N zero response of 0.01 mg/L and a 2.00 mg/L span response of 2.01 mg/L.

At 02:10, both station data loggers were synchronized to the platform clock. The recorded time difference was below 10 seconds and no automatic-monitoring data were excluded for calibration failure on 14 August.

The laboratory and station calibration records were filed under D12-CAL-0814 with instrument ID, operator, standard-lot, and review signature fields completed."""),
        "D13": ("D13_wastewater_process.md", "Binhe Fine Chemicals wastewater-process and facility record", "facility_record", """# D13 Binhe Fine Chemicals wastewater-process and facility record

Production wastewater at Binhe Fine Chemicals Co., Ltd. arises from the B-4 fine-chemical workshop, equipment wash room, and raw-material staging-area washdown points. The collection sump, lift pump, terminal equalization basin, in-plant treatment system, and biological treatment unit are all constructed, operated, and maintained by the company.

Wastewater enters the 80 m³ collection sump, is lifted to the 450 m³ terminal equalization basin, and is then routed either to the in-plant treatment system or through the E-17 external discharge pipe to R-BEC. The terminal basin contains level instrument LT-17; B-4 wash-water inflow is measured by FT-B4-03 and E-17 discharge flow is measured by FT-17.

At 09:30 on 14 August, terminal-basin effluent was fully returned to the in-plant treatment system. At 16:00 on 15 August, the biological-treatment unit inlet NH3-N was 7.9 mg/L and outlet NH3-N was 1.2 mg/L.

XV-17, FT-17, and AS-17 are installed on the terminal-basin discharge line. Their operating status is recorded together with the basin level, B-4 wastewater transfer, and the E-17 mixed-sample or valve-close confirmation sample.

The facility register identifies the company as the responsible enterprise for each named production, collection, treatment, and outlet asset in this document."""),
        "D14": ("D14_investigation_procedure.md", "Binhe water-quality anomaly investigation procedure", "procedure_document", """# D14 Binhe water-quality anomaly investigation procedure

The anomaly investigation team consists of the industrial-park environmental duty officer, river-inspection team, laboratory duty staff, and the enterprise environmental manager. The duty platform preserves original automatic-station data, while the enterprise environmental manager provides outlet operation, valve-state, and treatment-facility records.

For an automatic-station alert, the duty officer first records the station, indicator, alert time, and trigger. The river-inspection team checks the connected river reaches and relevant external water facilities; each check retains location, time, equipment state, field photographs, and sample identifiers where sampling occurs.

Source comparison uses the registered river direction, outlet operation time, daily hydraulic travel intervals, target-station observations, and alternative-source samples. The investigation record keeps supporting evidence, contradictory evidence, and unresolved gaps separately.

The conclusion reviewer verifies that monitoring values are compared in matching units and that sample identities retain collection time, location, and sampled object. The reviewer records whether the evidence supports, weakens, excludes, or leaves unresolved each candidate explanation.

The completed event file contains the duty log, automatic-station data, source-operation records, field-inspection records, laboratory report, hydraulic record, weather record, and the final review note."""),
        "D15": ("D15_p02_rainwater_system.md", "P-02 industrial-park stormwater-system operation record", "facility_record", """# D15 P-02 industrial-park stormwater-system operation record

P-02 is the terminal outlet for the Binhe Industrial Park road and roof stormwater network. It is maintained by the Binhe Industrial Park Operations Center. The stormwater lift well has an effective volume of 120 m³ and the valve chamber is on the right bank of R-BEC at chainage 7.4 km, 186 m from the E-17 valve chamber.

At 20:00 on 13 August, the P-02 interception valve was closed, the stormwater pump had not run, and the level sensor read 0.31 m. The operating sheet identified the equipment as P02-20260813.

On 14 August, the interception valve remained closed; the maximum stormwater-well level was 0.39 m and the stormwater pump did not start. At 10:15, valve-chamber sealing was checked and no standing-water overflow was observed.

At 20:00 on 15 August, the interception valve was closed, cumulative stormwater-pump runtime was 0 minutes, and the level sensor read 0.29 m. The operating sheet identified the equipment as P02-20260815.

P-02 belongs to the stormwater network and has no connecting pipe to the E-17 production-wastewater discharge line."""),
        "D16": ("D16_independent_water_system_registry.md", "Independent water-system and western-park facility registry", "spatial_registry", """# D16 Independent water-system and western-park facility registry

R-WEST is located in the western industrial park. S-WEST is located 2.1 km upstream of the western detention lake; R-WEST flows through that lake and then into the irrigation-and-drainage canal system.

The E-99 outlet of the West Park Wastewater Treatment Plant is located 1.4 km upstream of S-WEST on R-WEST. E-99 and the treatment plant are registered as the outlet and operating enterprise for the western-park system.

R-BEI flows to the northern flood-storage pond and includes station S-BEI. R-BAY is a tidal monitoring reach outside the estuary and includes station S-BAY; the distance to the R-HHXG downstream control gate is 18.6 km in a straight line.

The registry records R-BEC/R-HHXG, R-BEI, R-BAY, and R-WEST as separate water-system branches for operational monitoring, hydraulic calculation, and source comparison.

No facility in the western-park registry is connected to E-17, O-09, A-03, or P-02 in the Binhe R-BEC/R-HHXG investigation area."""),
    }


def build() -> tuple[dict, dict, dict]:
    catalog, schema = make_catalog()
    all_docs = {"D1": ("D1_auto_monitoring_ledger.md", "滨河流域自动水质监测三日连续台账", "monitoring_ledger", make_monitoring_text())} | DOCS
    active_doc_ids = {f"D{index}" for index in range(1, 17)}
    docs = {doc_id: value for doc_id, value in all_docs.items() if doc_id in active_doc_ids}
    entities: dict[str, dict] = {}
    records: list[dict] = []
    relations: list[dict] = []
    triple_index = 1
    edge_index = 1

    classes = {row["id"]: row for row in catalog["atomic_classes"]}
    rel_ids = {row["id"] for row in catalog["relations"]}
    attr_ids = {row["id"] for row in catalog["attributes"]}
    # The generator retains legacy source definitions below, but only D1-D16
    # form the published business-document set for this scenario.
    doc_text = {doc_id: value[3] for doc_id, value in all_docs.items()}
    doc_file = {doc_id: value[0] for doc_id, value in all_docs.items()}

    def entity(label: str, class_id: str = "EnvironmentalEntity", doc: str = "D5") -> str:
        if label not in entities:
            entities[label] = {"id": "N_" + str(len(entities) + 1).zfill(4), "label": label, "kind": "Entity", "source": doc, "description": "", "properties": [{"class": class_id}]}
        return entities[label]["id"]

    def evidence_locator(doc: str, excerpt: str) -> str:
        text = doc_text[doc]
        if excerpt not in text:
            raise ValueError(f"Evidence not found: {doc} :: {excerpt[:80]}")
        line = text[: text.index(excerpt)].count("\n") + 1
        return f"{doc}:L{line}"

    def add(doc: str, subject: str, predicate: str, obj: str, excerpt: str, object_type: str = "entity", subject_class: str = "EnvironmentalEntity", object_class: str = "EnvironmentalEntity") -> None:
        nonlocal triple_index, edge_index
        if doc not in active_doc_ids:
            return
        if predicate not in rel_ids | attr_ids:
            raise ValueError(f"Unknown predicate {predicate}")
        entity(subject, subject_class, doc)
        if object_type == "entity":
            entity(obj, object_class, doc)
        row = {
            "triple_id": f"T{triple_index:04d}", "subject": subject, "predicate": predicate, "object": str(obj),
            "object_type": object_type, "source_document": doc_file[doc], "evidence": excerpt,
            "evidence_locator": evidence_locator(doc, excerpt), "confidence": 0.99, "extraction_rule": "uniview-v14-authored-corpus",
        }
        triple_index += 1
        records.append(row)
        if predicate in rel_ids:
            relations.append({"id": edge_index, "triple_id": row["triple_id"], "source": entities[subject]["id"], "target": entities[obj]["id"], "property": predicate, "label": next(x["label"] for x in catalog["relations"] if x["id"] == predicate), "source_title": doc_file[doc], "chunk_index": 1, "confidence": 0.99, "evidence_text": excerpt, "evidence": doc_file[doc], "stage": 0})
            edge_index += 1

    # Core named entities and indicators.
    for label, cls in [("S-UP1", "MonitoringStation"), ("S-BEC", "MonitoringStation"), ("S-HHXG", "MonitoringStation"), ("S-BEI", "MonitoringStation"), ("S-BAY", "MonitoringStation"), ("S-WEST", "MonitoringStation"), ("E-17", "DischargeOutlet"), ("O-09", "PumpStation"), ("A-03", "AgriculturalDrain"), ("P-02", "RainwaterOutlet"), ("E-99", "DischargeOutlet"), ("R-BEC", "RiverReach"), ("R-HHXG", "RiverReach"), ("R-BEI", "RiverReach"), ("R-BAY", "RiverReach"), ("R-WEST", "RiverReach"), ("NH3-N", "EnvironmentalIndicator"), ("TN", "EnvironmentalIndicator"), ("DO", "EnvironmentalIndicator"), ("Chl-a", "EnvironmentalIndicator"), ("滨河精细化工有限公司", "Enterprise"), ("西部园区污水处理厂", "Enterprise"), ("老城区排水管理所", "OperatingOrganization"), ("农田水务站", "OperatingOrganization"), ("滨河工业园运行管理中心", "OperatingOrganization"), ("园区综合监控平台", "OperatingOrganization"), ("末端调节池", "Facility"), ("B-4 车间", "Facility"), ("集水井", "Facility"), ("提升泵", "Facility"), ("厂内处理系统", "Facility"), ("设备清洗间", "Facility"), ("原料暂存区", "Facility"), ("生化单元", "Facility"), ("LT-17", "Facility"), ("FT-B4-03", "FlowMeter"), ("XV-17", "Valve"), ("FT-17", "FlowMeter"), ("AS-17", "AutomaticSampler"), ("P-1", "Facility"), ("P-2", "Facility"), ("Q-A03", "FlowMeter"), ("P-01", "Facility"), ("MET-P01-02", "Facility"), ("P-02 雨水提升井", "Facility")]:
        entity(label, cls)

    d1_table = "| 日期时间 | S-UP1 | S-BEC | S-HHXG | S-BEI | S-BAY | S-WEST |"
    for date in DATES:
        for time in TIMES:
            for station in STATIONS:
                nh3, tn, do = MONITORING[date][station][time]
                obs = f"OBS:{station}:{date}T{time}"
                excerpt = next(line for line in doc_text["D1"].splitlines() if line.startswith(f"| {date[5:]} {time} "))
                add("D1", obs, "observedAtStation", station, excerpt, "entity", "Observation", "MonitoringStation")
                add("D1", obs, "observedAt", f"{date}T{time}:00", excerpt, "time", "Observation")
                add("D1", obs, "observedNH3N", f"{nh3:g}", excerpt, "number", "Observation")
                add("D1", obs, "observedTN", f"{tn:g}", excerpt, "number", "Observation")
                add("D1", obs, "observedDO", f"{do:g}", excerpt, "number", "Observation")

    # D2 outlet operation and samples.
    e2 = "2026 年 8 月 14 日，B-4 批次 01:40 至 04:50 的高盐清洗废液进入末端调节池。XV-17 于 05:20 开启、06:25 关闭，时段平均流量为 4200 m³/h。05:20 混合样 E17-0814-0520 的 NH3-N 为 19.954 mg/L，TN 为 42.812 mg/L，电导率为 13.84 mS/cm，氯离子为 1108.4 mg/L。"
    outlet_equipment_excerpt = "E-17 设在滨河精细化工有限公司 450 m³ 末端调节池出水管线上，配置电磁流量计 FT-17、气动切断阀 XV-17 和自动留样器 AS-17。E-17 出水经企业外排管进入 R-BEC 右岸护砌段。"
    add("D2", "E-17", "dischargesTo", "R-BEC", outlet_equipment_excerpt, "entity", "DischargeOutlet", "RiverReach")
    for facility, class_id in [("E-17", "DischargeOutlet"), ("末端调节池", "Facility"), ("XV-17", "Valve"), ("FT-17", "FlowMeter"), ("AS-17", "AutomaticSampler")]:
        add("D2", facility, "belongsToEnterprise", "滨河精细化工有限公司", outlet_equipment_excerpt, "entity", class_id, "Enterprise")
        add("D2", "滨河精细化工有限公司", "hasFacility", facility, outlet_equipment_excerpt, "entity", "Enterprise", class_id)
    add("D2", "滨河精细化工有限公司", "hasFacility", "末端调节池", outlet_equipment_excerpt, "entity", "Enterprise", "Facility")
    add("D2", "XV-17", "controlsDischarge", "E-17", outlet_equipment_excerpt, "entity", "Valve", "DischargeOutlet")
    add("D2", "FT-17", "measuresFlowOf", "E-17", outlet_equipment_excerpt, "entity", "FlowMeter", "DischargeOutlet")
    add("D2", "AS-17", "collectsSampleFrom", "E-17", outlet_equipment_excerpt, "entity", "AutomaticSampler", "DischargeOutlet")
    add("D2", "E-17", "dischargeStartedAt", "2026-08-13T04:50:00", "2026 年 8 月 13 日，B-4 批次设备清洗完成后，XV-17 于 04:50 开启、05:30 关闭，时段平均流量为 2500 m³/h。05:05 取得混合样 E17-0813-0505，NH3-N 为 9.8 mg/L，TN 为 24.6 mg/L。", "time", "DischargeOutlet")
    add("D2", "E-17", "dischargeEndedAt", "2026-08-13T05:30:00", "2026 年 8 月 13 日，B-4 批次设备清洗完成后，XV-17 于 04:50 开启、05:30 关闭，时段平均流量为 2500 m³/h。05:05 取得混合样 E17-0813-0505，NH3-N 为 9.8 mg/L，TN 为 24.6 mg/L。", "time", "DischargeOutlet")
    add("D2", "E-17", "dischargeFlow", "2500", "2026 年 8 月 13 日，B-4 批次设备清洗完成后，XV-17 于 04:50 开启、05:30 关闭，时段平均流量为 2500 m³/h。05:05 取得混合样 E17-0813-0505，NH3-N 为 9.8 mg/L，TN 为 24.6 mg/L。", "number", "DischargeOutlet")
    for predicate, value, typ in [("dischargeStartedAt", "2026-08-14T05:20:00", "time"), ("dischargeEndedAt", "2026-08-14T06:25:00", "time"), ("dischargeFlow", "4200", "number")]:
        add("D2", "E-17", predicate, value, e2, typ, "DischargeOutlet")
    for sample, date, timestamp, metrics, excerpt in [
        ("E17-0813-0505", "2026-08-13", "2026-08-13T05:05:00", [("sampleNH3N", "9.8"), ("sampleTN", "24.6")], "2026 年 8 月 13 日，B-4 批次设备清洗完成后，XV-17 于 04:50 开启、05:30 关闭，时段平均流量为 2500 m³/h。05:05 取得混合样 E17-0813-0505，NH3-N 为 9.8 mg/L，TN 为 24.6 mg/L。"),
        ("E17-0814-0520", "2026-08-14", "2026-08-14T05:20:00", [("sampleNH3N", "19.954"), ("sampleTN", "42.812"), ("conductivity", "13.84"), ("chloride", "1108.4")], e2),
        ("E17-0814-0640", "2026-08-14", "2026-08-14T06:40:00", [("sampleNH3N", "18.7"), ("sampleTN", "40.1"), ("conductivity", "13.55"), ("chloride", "1084")], "8 月 14 日 06:40 取得关阀确认样 E17-0814-0640，NH3-N 为 18.7 mg/L，TN 为 40.1 mg/L，电导率为 13.55 mS/cm，氯离子为 1084 mg/L。该样品记录于 FT-17 停止计量后的排口管段清空检查单。"),
        ("E17-0815-T01", "2026-08-15", "2026-08-15T08:00:00", [("sampleNH3N", "8.7"), ("sampleTN", "21.4"), ("conductivity", "6.2"), ("chloride", "486")], "2026 年 8 月 15 日，XV-17 保持关闭，调节池存水由回流泵送入厂内处理系统。08:00 池内工艺控制样 E17-0815-T01 的 NH3-N 为 8.7 mg/L，TN 为 21.4 mg/L，电导率为 6.2 mS/cm，氯离子为 486 mg/L。"),
    ]:
        add("D2", sample, "sampleOf", "E-17", excerpt, "entity", "WaterSample", "DischargeOutlet")
        add("D2", sample, "sampleIdentifier", sample, excerpt, "string", "WaterSample")
        add("D2", sample, "sampleType", "排口混合水样" if sample != "E17-0815-T01" else "调节池工艺控制样", excerpt, "string", "WaterSample")
        add("D2", sample, "observedAt", timestamp, excerpt, "time", "WaterSample")
        for predicate, value in metrics:
            add("D2", sample, predicate, value, excerpt, "number", "WaterSample")

    # Static location and directional graph.
    bec_spatial_excerpt = "R-BEC 自上游分水闸至与 R-HHXG 汇口的测绘长度为 12.4 km，里程以两河汇口为 0.0 km、向上游递增。A-03 支渠汇入口位于上游 12.4 km 处，S-UP1 位于上游 11.8 km 处，E-17 位于上游 9.6 km 处，P-02 位于上游 7.4 km 处，S-BEC 位于上游 6.0 km 处。"
    for subject, pred, obj, excerpt, scls, ocls in [
        ("S-UP1", "locatedOn", "R-BEC", bec_spatial_excerpt, "MonitoringStation", "RiverReach"),
        ("S-BEC", "locatedOn", "R-BEC", bec_spatial_excerpt, "MonitoringStation", "RiverReach"),
        ("S-HHXG", "locatedOn", "R-HHXG", "R-HHXG 自与 R-BEC 汇口至下游控制闸的测绘长度为 15.1 km。O-09 汇入口位于 R-HHXG 下游 6.7 km 处，S-HHXG 位于下游 14.7 km 处。S-BEC 至 S-HHXG 的沿河距离为 20.7 km，其中 R-BEC 河段为 6.0 km，R-HHXG 河段为 14.7 km。", "MonitoringStation", "RiverReach"),
        ("A-03", "dischargesTo", "R-BEC", bec_spatial_excerpt, "AgriculturalDrain", "RiverReach"),
        ("O-09", "dischargesTo", "R-HHXG", "R-HHXG 自与 R-BEC 汇口至下游控制闸的测绘长度为 15.1 km。O-09 汇入口位于 R-HHXG 下游 6.7 km 处，S-HHXG 位于下游 14.7 km 处。S-BEC 至 S-HHXG 的沿河距离为 20.7 km，其中 R-BEC 河段为 6.0 km，R-HHXG 河段为 14.7 km。", "PumpStation", "RiverReach"),
        ("P-02", "dischargesTo", "R-BEC", "E-17 至 S-BEC 的沿河距离为 3.6 km。E-17 排口中心线距常水位岸线 1.8 m。P-02 位于 E-17 下游 2.2 km，P-02 属于园区雨水系统，E-17 属于生产废水系统。", "RainwaterOutlet", "RiverReach"),
        ("R-BEC", "flowsInto", "R-HHXG", "R-HHXG 自与 R-BEC 汇口至下游控制闸的测绘长度为 15.1 km。O-09 汇入口位于 R-HHXG 下游 6.7 km 处，S-HHXG 位于下游 14.7 km 处。S-BEC 至 S-HHXG 的沿河距离为 20.7 km，其中 R-BEC 河段为 6.0 km，R-HHXG 河段为 14.7 km。", "RiverReach", "RiverReach"),
        # These are direct chainage-order assertions from the first D5
        # paragraph.  Keeping them explicit lets the graph answer comparison
        # questions about S-UP1 without asking the UI to infer an ordering
        # from five independent kilometre attributes.
        ("A-03", "upstreamOf", "S-UP1", bec_spatial_excerpt, "AgriculturalDrain", "MonitoringStation"),
        ("S-UP1", "upstreamOf", "E-17", bec_spatial_excerpt, "MonitoringStation", "DischargeOutlet"),
        ("S-UP1", "upstreamOf", "S-BEC", bec_spatial_excerpt, "MonitoringStation", "MonitoringStation"),
        ("E-17", "upstreamOf", "P-02", bec_spatial_excerpt, "DischargeOutlet", "RainwaterOutlet"),
        ("E-17", "upstreamOf", "S-BEC", bec_spatial_excerpt, "DischargeOutlet", "MonitoringStation"),
        ("P-02", "upstreamOf", "S-BEC", bec_spatial_excerpt, "RainwaterOutlet", "MonitoringStation"),
        ("R-BEC", "upstreamOf", "S-BEC", bec_spatial_excerpt, "RiverReach", "MonitoringStation"),
        ("S-BEC", "upstreamOf", "R-HHXG", "R-HHXG 自与 R-BEC 汇口至下游控制闸的测绘长度为 15.1 km。O-09 汇入口位于 R-HHXG 下游 6.7 km 处，S-HHXG 位于下游 14.7 km 处。S-BEC 至 S-HHXG 的沿河距离为 20.7 km，其中 R-BEC 河段为 6.0 km，R-HHXG 河段为 14.7 km。", "MonitoringStation", "RiverReach"),
        ("R-HHXG", "upstreamOf", "S-HHXG", "R-HHXG 自与 R-BEC 汇口至下游控制闸的测绘长度为 15.1 km。O-09 汇入口位于 R-HHXG 下游 6.7 km 处，S-HHXG 位于下游 14.7 km 处。S-BEC 至 S-HHXG 的沿河距离为 20.7 km，其中 R-BEC 河段为 6.0 km，R-HHXG 河段为 14.7 km。", "RiverReach", "MonitoringStation"),
        ("S-BEI", "locatedOn", "R-BEI", "S-BEI 位于北郊支流 R-BEI 的 4.2 km 处，R-BEI 流向北部蓄滞塘。S-BAY 位于入海口外侧 R-BAY 潮汐监测段，距 R-HHXG 下游控制闸直线距离 18.6 km。S-WEST 位于西部园区 R-WEST 河段，R-WEST 汇入西部调蓄湖后进入灌排渠系。", "MonitoringStation", "RiverReach"),
        ("S-BAY", "locatedOn", "R-BAY", "S-BEI 位于北郊支流 R-BEI 的 4.2 km 处，R-BEI 流向北部蓄滞塘。S-BAY 位于入海口外侧 R-BAY 潮汐监测段，距 R-HHXG 下游控制闸直线距离 18.6 km。S-WEST 位于西部园区 R-WEST 河段，R-WEST 汇入西部调蓄湖后进入灌排渠系。", "MonitoringStation", "RiverReach"),
        ("S-WEST", "locatedOn", "R-WEST", "S-BEI 位于北郊支流 R-BEI 的 4.2 km 处，R-BEI 流向北部蓄滞塘。S-BAY 位于入海口外侧 R-BAY 潮汐监测段，距 R-HHXG 下游控制闸直线距离 18.6 km。S-WEST 位于西部园区 R-WEST 河段，R-WEST 汇入西部调蓄湖后进入灌排渠系。", "MonitoringStation", "RiverReach"),
    ]:
        add("D5", subject, pred, obj, excerpt, "entity", scls, ocls)
    for subject, value, excerpt, cls in [("R-BEC", "12.4", bec_spatial_excerpt, "RiverReach"), ("R-HHXG", "15.1", "R-HHXG 自与 R-BEC 汇口至下游控制闸的测绘长度为 15.1 km。O-09 汇入口位于 R-HHXG 下游 6.7 km 处，S-HHXG 位于下游 14.7 km 处。S-BEC 至 S-HHXG 的沿河距离为 20.7 km，其中 R-BEC 河段为 6.0 km，R-HHXG 河段为 14.7 km。", "RiverReach")]:
        add("D5", subject, "reachLength", value, excerpt, "number", cls)
    for subject, value in [("A-03", "12.4"), ("S-UP1", "11.8"), ("E-17", "9.6"), ("P-02", "7.4"), ("S-BEC", "6.0")]:
        add("D5", subject, "riverKilometer", value, bec_spatial_excerpt, "number", "SpatialEntity")

    # Hydrology by day, including every documented segment.
    hydrology = {
        "2026-08-13": ("9.6", "10.9", "1.28", "1.37", "36-47", "224-260"),
        "2026-08-14": ("9.8", "11.2", "1.33", "1.45", "35-45", "220-250"),
        "2026-08-15": ("9.4", "10.8", "1.22", "1.34", "38-50", "230-271"),
    }
    for date, (bec_flow, hhxg_flow, bec_speed, hhxg_speed, e17_bec, bec_hhxg) in hydrology.items():
        human_date = f"{date[:4]} 年 {int(date[5:7])} 月 {int(date[8:])} 日"
        excerpt = next(p for p in doc_text["D6"].split("\n\n") if human_date in p)
        for reach, flow, speed in [("R-BEC", bec_flow, bec_speed), ("R-HHXG", hhxg_flow, hhxg_speed)]:
            period = f"HYDRO:{reach}:{date}"
            entity(period, "HydraulicSegment", "D6")
            add("D6", period, "meanFlow", flow, excerpt, "number", "HydraulicSegment")
            add("D6", period, "meanVelocity", speed, excerpt, "number", "HydraulicSegment")
            add("D6", reach, "gateState", "常规开度", excerpt, "string", "RiverReach")
            add("D6", reach, "hasBackflow", "false", excerpt, "boolean", "RiverReach")
        if date == "2026-08-14":
            add("D6", "R-BEC", "waterTemperatureMin", "24.1", excerpt, "number", "RiverReach")
            add("D6", "R-BEC", "waterTemperatureMax", "24.8", excerpt, "number", "RiverReach")
        for source, target, duration in [("S-UP1", "S-BEC", "70-86" if date == "2026-08-14" else "75-92" if date == "2026-08-13" else "80-98"), ("E-17", "S-BEC", e17_bec), ("S-BEC", "O-09汇入口", "72-84" if date == "2026-08-14" else "76-90" if date == "2026-08-13" else "80-96"), ("O-09汇入口", "S-HHXG", "148-166" if date == "2026-08-14" else "148-170" if date == "2026-08-13" else "150-175")]:
            subject = source if date == "2026-08-14" else f"{source}:{date}"
            if date != "2026-08-14":
                entity(subject, "HydraulicSegment", "D6")
            add("D6", subject, "travelTimeTo", f"{target}|{duration}min", excerpt, "string", "SpatialEntity")

    # Pump and agricultural records.
    for sample, time, nh3, tn, cond, chloride, excerpt in [
        ("O09-0814-0350", "2026-08-14T03:50:00", "0.31", "1.42", "0.6", "<90", "2026 年 8 月 14 日，P-1 在 04:18—04:46、05:32—05:58、07:03—07:31、09:46—10:14、12:38—13:06、16:15—16:44 运行，单次泵送流量为 47—54 m³/h。03:50 留样 O09-0814-0350 的 NH3-N 为 0.31 mg/L、TN 为 1.42 mg/L；07:20 留样 O09-0814-0720 的 NH3-N 为 0.29 mg/L、TN 为 1.36 mg/L；两个样品电导率均为 0.6 mS/cm，氯离子均低于 90 mg/L。"),
        ("O09-0814-0720", "2026-08-14T07:20:00", "0.29", "1.36", "0.6", "<90", "2026 年 8 月 14 日，P-1 在 04:18—04:46、05:32—05:58、07:03—07:31、09:46—10:14、12:38—13:06、16:15—16:44 运行，单次泵送流量为 47—54 m³/h。03:50 留样 O09-0814-0350 的 NH3-N 为 0.31 mg/L、TN 为 1.42 mg/L；07:20 留样 O09-0814-0720 的 NH3-N 为 0.29 mg/L、TN 为 1.36 mg/L；两个样品电导率均为 0.6 mS/cm，氯离子均低于 90 mg/L。"),
        ("A03-0814-0540", "2026-08-14T05:40:00", "0.27", "1.51", "0.4", "<75", "2026 年 8 月 14 日，3 号田块 04:40—06:10 轮灌，A-03 回水时段为 05:00—07:40，平均流量为 0.031 m³/s。05:40 样品 A03-0814-0540 的 NH3-N 为 0.27 mg/L、TN 为 1.51 mg/L、电导率为 0.4 mS/cm、氯离子低于 75 mg/L；09:40 样品 A03-0814-0940 的 NH3-N 为 0.25 mg/L、TN 为 1.46 mg/L、电导率为 0.4 mS/cm、氯离子低于 75 mg/L。"),
        ("A03-0814-0940", "2026-08-14T09:40:00", "0.25", "1.46", "0.4", "<75", "2026 年 8 月 14 日，3 号田块 04:40—06:10 轮灌，A-03 回水时段为 05:00—07:40，平均流量为 0.031 m³/s。05:40 样品 A03-0814-0540 的 NH3-N 为 0.27 mg/L、TN 为 1.51 mg/L、电导率为 0.4 mS/cm、氯离子低于 75 mg/L；09:40 样品 A03-0814-0940 的 NH3-N 为 0.25 mg/L、TN 为 1.46 mg/L、电导率为 0.4 mS/cm、氯离子低于 75 mg/L。"),
    ]:
        doc = "D3" if sample.startswith("O09") else "D4"
        source = "O-09" if sample.startswith("O09") else "A-03"
        add(doc, sample, "sampleOf", source, excerpt, "entity", "WaterSample", "PumpStation" if source == "O-09" else "AgriculturalDrain")
        add(doc, sample, "sampleIdentifier", sample, excerpt, "string", "WaterSample")
        add(doc, sample, "sampleType", "设施留样", excerpt, "string", "WaterSample")
        add(doc, sample, "observedAt", time, excerpt, "time", "WaterSample")
        for predicate, value in [("sampleNH3N", nh3), ("sampleTN", tn), ("conductivity", cond), ("chloride", chloride)]:
            add(doc, sample, predicate, value, excerpt, "number", "WaterSample")
    o09_asset_excerpt = "O-09 由老城区排水管理所运行维护，位于老城区截流支管末端，湿井有效容积为 96 m³，配置两台 55 kW 潜水泵 P-1 和 P-2。湿井液位达到 2.40 m 时自动启泵，降至 0.95 m 时自动停泵；P-1 为常用泵，P-2 为备用泵。出水经 DN600 压力管进入 R-HHXG 左岸汇入口。"
    add("D3", "O-09", "operatedBy", "老城区排水管理所", o09_asset_excerpt, "entity", "PumpStation", "OperatingOrganization")
    for pump in ("P-1", "P-2"):
        add("D3", "O-09", "hasFacility", pump, o09_asset_excerpt, "entity", "PumpStation", "Facility")
    add("D3", "O-09", "pumpState", "液位联动间歇运行", o09_asset_excerpt, "string", "PumpStation")
    add("D3", "O-09", "flowDuringWindow", "54", "2026 年 8 月 14 日，P-1 在 04:18—04:46、05:32—05:58、07:03—07:31、09:46—10:14、12:38—13:06、16:15—16:44 运行，单次泵送流量为 47—54 m³/h。03:50 留样 O09-0814-0350 的 NH3-N 为 0.31 mg/L、TN 为 1.42 mg/L；07:20 留样 O09-0814-0720 的 NH3-N 为 0.29 mg/L、TN 为 1.36 mg/L；两个样品电导率均为 0.6 mS/cm，氯离子均低于 90 mg/L。", "number", "PumpStation")
    add("D4", "A-03", "irrigationState", "轮灌回水", "2026 年 8 月 14 日，3 号田块 04:40—06:10 轮灌，A-03 回水时段为 05:00—07:40，平均流量为 0.031 m³/s。05:40 样品 A03-0814-0540 的 NH3-N 为 0.27 mg/L、TN 为 1.51 mg/L、电导率为 0.4 mS/cm、氯离子低于 75 mg/L；09:40 样品 A03-0814-0940 的 NH3-N 为 0.25 mg/L、TN 为 1.46 mg/L、电导率为 0.4 mS/cm、氯离子低于 75 mg/L。", "string", "AgriculturalDrain")
    a03_asset_excerpt = "A-03 是灌区 3 号田块的尾水沟，由农田水务站运行管理，沟渠汇入 S-UP1 上游 0.60 km 处的支渠。沟口安装超声流量计 Q-A03，灌溉阀组由农田水务站按排班控制。"
    add("D4", "A-03", "operatedBy", "农田水务站", a03_asset_excerpt, "entity", "AgriculturalDrain", "OperatingOrganization")
    add("D4", "A-03", "hasFacility", "Q-A03", a03_asset_excerpt, "entity", "AgriculturalDrain", "FlowMeter")

    # Laboratory fingerprint samples.
    lab_excerpt = "S-BEC-0814-0600 的 NH3-N 为 2.86 mg/L，TN 为 6.70 mg/L，电导率为 2.0 mS/cm，氯离子为 176 mg/L。S-HHXG-0814-1000 的 NH3-N 为 3.08 mg/L，TN 为 6.25 mg/L，电导率为 1.9 mS/cm，氯离子为 171 mg/L。O09-0814-0350 的 NH3-N 为 0.31 mg/L、TN 为 1.42 mg/L；A03-0814-0540 的 NH3-N 为 0.27 mg/L、TN 为 1.51 mg/L。"
    for sample, station, timestamp, metrics in [("S-BEC-0814-0600", "S-BEC", "2026-08-14T06:00:00", [("sampleNH3N", "2.86"), ("sampleTN", "6.70"), ("conductivity", "2.0"), ("chloride", "176")]), ("S-HHXG-0814-1000", "S-HHXG", "2026-08-14T10:00:00", [("sampleNH3N", "3.08"), ("sampleTN", "6.25"), ("conductivity", "1.9"), ("chloride", "171")])]:
        add("D7", sample, "sampleOf", station, lab_excerpt, "entity", "WaterSample", "MonitoringStation")
        add("D7", sample, "sampleIdentifier", sample, lab_excerpt, "string", "WaterSample")
        add("D7", sample, "sampleType", "河道复核样", lab_excerpt, "string", "WaterSample")
        add("D7", sample, "observedAt", timestamp, lab_excerpt, "time", "WaterSample")
        for predicate, value in metrics:
            add("D7", sample, predicate, value, lab_excerpt, "number", "WaterSample")

    # Event actions and thresholds.
    alert_excerpt = "06:12，S-BEC 自动站发出氨氮异常提示，事件编号登记为 BH-20260814-01。值班平台通知园区环保值班员、河道巡查组和实验室值班人员。"
    actions = [("ACTION:BH-20260814-01:ALERT", "2026-08-14T06:12:00", "氨氮异常提示", "S-BEC", alert_excerpt), ("ACTION:BH-20260814-01:CLOSE_E17", "2026-08-14T06:25:00", "关闭 XV-17", "S-BEC", "06:25，企业环保值班员关闭 E-17 气动切断阀 XV-17，锁定手动旁路阀位置，停止末端调节池对外排放。06:32，B-4 车间停止向调节池继续进水；06:40，现场取得 E17-0814-0640 确认样。"), ("ACTION:BH-20260814-01:CHECK_O09", "2026-08-14T07:10:00", "O-09 现场检查", "S-HHXG", "07:10，巡查组完成 O-09 现场检查；07:35，巡查组完成 A-03 沟口检查。两处现场分别留存设备状态、沟口或井内液位、照片和坐标记录.".replace(".", "。")), ("ACTION:BH-20260814-01:CHECK_A03", "2026-08-14T07:35:00", "A-03 沟口检查", "S-UP1", "07:10，巡查组完成 O-09 现场检查；07:35，巡查组完成 A-03 沟口检查。两处现场分别留存设备状态、沟口或井内液位、照片和坐标记录。")]
    for action, when, status, station, excerpt in actions:
        add("D8", action, "actionAt", when, excerpt, "time", "ResponseAction")
        add("D8", action, "actionStatus", status, excerpt, "string", "ResponseAction")
        add("D8", action, "concernsStation", station, excerpt, "entity", "ResponseAction", "MonitoringStation")
    for name, indicator, value, operator, duration, excerpt in [("THRESHOLD:NH3_ALERT", "NH3-N", "2.0", "gt", "0", "自动站 NH3-N 高于本站前 24 小时中位值三倍，或 NH3-N 高于 2.0 mg/L 时，平台生成氨氮异常提示。异常提示记录站点、时间、指标值和触发条件。"), ("THRESHOLD:DO_WARNING", "DO", "4.0", "lt", "2", "DO 低于 4.0 mg/L 且连续两个自动监测周期均低于 4.0 mg/L 时，登记溶解氧预警。DO 低于 3.0 mg/L 时，登记严重低氧。"), ("THRESHOLD:SEVERE_DO", "DO", "3.0", "lt", "0", "DO 低于 4.0 mg/L 且连续两个自动监测周期均低于 4.0 mg/L 时，登记溶解氧预警。DO 低于 3.0 mg/L 时，登记严重低氧。"), ("THRESHOLD:ALGAE", "Chl-a", "30", "gt", "72", "叶绿素 a 高于 30 μg/L 且持续 72 小时以上时，登记藻类暴发风险。叶绿素 a 的单次测定结果记录采样时间、站点和检测值。"), ("THRESHOLD:RECOVERY", "DO", "4.0", "gte", "2", "恢复判定采用 DO 回升至不低于 4.0 mg/L，且后续两个自动监测周期不低于 4.0 mg/L 的条件。恢复记录保存对应的自动站数据和复核样数据。")]:
        add("D9", name, "usesIndicator", indicator, excerpt, "entity", "Threshold", "EnvironmentalIndicator")
        add("D9", name, "thresholdValue", value, excerpt, "number", "Threshold")
        add("D9", name, "comparisonOperator", operator, excerpt, "string", "Threshold")
        add("D9", name, "requiredConsecutiveReadings" if name in {"THRESHOLD:DO_WARNING", "THRESHOLD:RECOVERY"} else "requiredDurationHours", duration, excerpt, "number", "Threshold")

    # Ecological follow-up.
    add("D10", "OBS:S-BAY:2026-08-14T06:00", "observedChlorophyllA", "4.1", "8 月 14 日 06:00，S-BAY 叶绿素 a 为 4.1 μg/L。8 月 14 日 18:20，S-HHXG 叶绿素 a 复测值为 12.4 μg/L。叶绿素 a 样品由实验室批次 WQ-20260814-05 分析。", "number", "Observation")
    add("D10", "OBS:S-BAY:2026-08-14T06:00", "observedAtStation", "S-BAY", "8 月 14 日 06:00，S-BAY 叶绿素 a 为 4.1 μg/L。8 月 14 日 18:20，S-HHXG 叶绿素 a 复测值为 12.4 μg/L。叶绿素 a 样品由实验室批次 WQ-20260814-05 分析。", "entity", "Observation", "MonitoringStation")
    add("D10", "OBS:S-BAY:2026-08-14T06:00", "observedAt", "2026-08-14T06:00:00", "8 月 14 日 06:00，S-BAY 叶绿素 a 为 4.1 μg/L。8 月 14 日 18:20，S-HHXG 叶绿素 a 复测值为 12.4 μg/L。叶绿素 a 样品由实验室批次 WQ-20260814-05 分析。", "time", "Observation")
    add("D10", "OBS:S-HHXG:2026-08-14T18:20", "observedChlorophyllA", "12.4", "8 月 14 日 06:00，S-BAY 叶绿素 a 为 4.1 μg/L。8 月 14 日 18:20，S-HHXG 叶绿素 a 复测值为 12.4 μg/L。叶绿素 a 样品由实验室批次 WQ-20260814-05 分析。", "number", "Observation")
    add("D10", "OBS:S-HHXG:2026-08-14T18:20", "observedAtStation", "S-HHXG", "8 月 14 日 06:00，S-BAY 叶绿素 a 为 4.1 μg/L。8 月 14 日 18:20，S-HHXG 叶绿素 a 复测值为 12.4 μg/L。叶绿素 a 样品由实验室批次 WQ-20260814-05 分析。", "entity", "Observation", "MonitoringStation")
    add("D10", "OBS:S-HHXG:2026-08-14T18:20", "observedAt", "2026-08-14T18:20:00", "8 月 14 日 06:00，S-BAY 叶绿素 a 为 4.1 μg/L。8 月 14 日 18:20，S-HHXG 叶绿素 a 复测值为 12.4 μg/L。叶绿素 a 样品由实验室批次 WQ-20260814-05 分析。", "time", "Observation")

    # Weather, calibration and processes.
    process_ownership_excerpt = "滨河精细化工有限公司的生产废水来自 B-4 精细化工车间、设备清洗间和原料暂存区地坪冲洗点。集水井、提升泵、末端调节池、厂内处理系统和生化单元均由该企业建设、运行和维护。废水先进入 80 m³ 集水井，再经提升泵进入 450 m³ 末端调节池；调节池出水可送往厂内处理系统，也可经 E-17 外排管进入 R-BEC。"
    for facility, class_id in [("B-4 车间", "Facility"), ("设备清洗间", "Facility"), ("原料暂存区", "Facility"), ("集水井", "Facility"), ("提升泵", "Facility"), ("末端调节池", "Facility"), ("厂内处理系统", "Facility"), ("生化单元", "Facility")]:
        add("D13", facility, "belongsToEnterprise", "滨河精细化工有限公司", process_ownership_excerpt, "entity", class_id, "Enterprise")
        add("D13", "滨河精细化工有限公司", "hasFacility", facility, process_ownership_excerpt, "entity", "Enterprise", "Facility")
    for source, target, target_class in [("集水井", "提升泵", "Facility"), ("提升泵", "末端调节池", "Facility"), ("末端调节池", "厂内处理系统", "Facility"), ("末端调节池", "E-17", "DischargeOutlet")]:
        add("D13", source, "routesTo", target, process_ownership_excerpt, "entity", "Facility", target_class)
    process_unit_excerpt = "8 月 14 日 09:30，调节池出水改为全部回流厂内处理系统。8 月 15 日 16:00，厂内生化单元进水 NH3-N 为 7.9 mg/L，出水 NH3-N 为 1.2 mg/L。"
    add("D13", "厂内处理系统", "routesTo", "生化单元", process_unit_excerpt, "entity", "Facility", "Facility")
    instrument_excerpt = "调节池液位计为 LT-17，B-4 清洗废液进池流量由 FT-B4-03 计量，E-17 外排流量由 FT-17 计量。"
    for facility, class_id in [("LT-17", "Facility"), ("FT-B4-03", "FlowMeter")]:
        add("D13", facility, "belongsToEnterprise", "滨河精细化工有限公司", instrument_excerpt, "entity", class_id, "Enterprise")
        add("D13", "滨河精细化工有限公司", "hasFacility", facility, instrument_excerpt, "entity", "Enterprise", "Facility")
    p01_asset_excerpt = "P-01 气象站位于滨河工业园综合楼屋顶，由园区综合监控平台运行维护，距 E-17 排口 0.9 km，距 A-03 沟口 2.6 km。气象站记录降雨量、气温、风向和风速，雨量计分辨率为 0.2 mm。"
    add("D11", "P-01", "operatedBy", "园区综合监控平台", p01_asset_excerpt, "entity", "Facility", "OperatingOrganization")
    add("D11", "P-01", "hasFacility", "MET-P01-02", "气象站设备编号为 MET-P01-02，8 月 13 日 20:00 至 8 月 15 日 24:00 设备状态为运行。", "entity", "Facility", "Facility")
    for date in DATES:
        weather_paragraphs = doc_text["D11"].split("\n\n")
        excerpt = weather_paragraphs[1] if date in {"2026-08-13", "2026-08-14"} else weather_paragraphs[2]
        add("D11", f"P-01:{date}", "rainfallDuringWindow", "0.0", excerpt, "number", "EnvironmentalEntity")
    add("D12", "D12-CAL-0814", "calibrationRecovery", "98.6", "8 月 14 日 00:20，实验室质控批次 D12-CAL-0814 建立。氨氮标准样回收率为 98.6%，总氮标准样回收率为 101.2%，溶解氧仪膜帽响应时间为 21 秒。", "number", "CalibrationSample")
    add("D12", "D12-CAL-0814", "equipmentStatus", "校准完成", "8 月 14 日 00:20，实验室质控批次 D12-CAL-0814 建立。氨氮标准样回收率为 98.6%，总氮标准样回收率为 101.2%，溶解氧仪膜帽响应时间为 21 秒。", "string", "CalibrationSample")
    add("D13", "末端调节池", "hasFacility", "XV-17", process_ownership_excerpt, "entity", "Facility", "Facility")
    add("D13", "末端调节池", "hasFacility", "FT-17", "调节池液位计为 LT-17，B-4 清洗废液进池流量由 FT-B4-03 计量，E-17 外排流量由 FT-17 计量。", "entity", "Facility", "Facility")
    investigation_excerpt = "异常调查由园区环保值班员、河道巡查组、实验室值班人员和企业环境管理员共同参与。值班平台负责保留自动站原始数据，企业环境管理员负责提供排口运行、阀门状态和处理设施运行记录。"
    for role in ("园区环保值班员", "河道巡查组", "实验室值班人员", "企业环境管理员"):
        add("D14", "PROCEDURE:滨河水质异常调查", "operatedBy", role, investigation_excerpt, "entity", "ResponseAction", "EnvironmentalEntity")
    p02_asset_excerpt = "P-02 是滨河工业园道路和屋面雨水管网的末端排口，由滨河工业园运行管理中心维护，雨水提升井有效容积为 120 m³。P-02 阀门井位于 R-BEC 上游 7.4 km 右岸，距 E-17 阀门井 186 m。"
    add("D15", "P-02", "operatedBy", "滨河工业园运行管理中心", p02_asset_excerpt, "entity", "RainwaterOutlet", "OperatingOrganization")
    add("D15", "P-02", "hasFacility", "P-02 雨水提升井", p02_asset_excerpt, "entity", "RainwaterOutlet", "Facility")
    p02_excerpt = "2026 年 8 月 14 日，P-02 截流阀处于关闭状态，雨水提升井最高液位为 0.39 m，雨水泵未启动。10:15 完成阀门井密封检查，井内无积水外溢。"
    add("D15", "P-02", "equipmentStatus", "截流阀关闭，雨水泵未启动", p02_excerpt, "string", "RainwaterOutlet")
    add("D15", "P-02", "pumpState", "not started", p02_excerpt, "string", "RainwaterOutlet")
    add("D15", "P-02", "flowDuringWindow", "0", p02_excerpt, "number", "RainwaterOutlet")
    e99_asset_excerpt = "R-WEST 位于西部园区，S-WEST 设在西部调蓄湖上游 2.1 km 处。R-WEST 经西部调蓄湖进入灌排渠系，西部园区污水处理厂的 E-99 排口位于 R-WEST 上游 1.4 km 处。"
    add("D16", "E-99", "dischargesTo", "R-WEST", e99_asset_excerpt, "entity", "DischargeOutlet", "RiverReach")
    add("D16", "E-99", "belongsToEnterprise", "西部园区污水处理厂", e99_asset_excerpt, "entity", "DischargeOutlet", "Enterprise")
    add("D16", "西部园区污水处理厂", "hasFacility", "E-99", e99_asset_excerpt, "entity", "Enterprise", "DischargeOutlet")

    # Daily source records retained as separate, evidence-bearing business documents.
    add("D17", "B-4 车间", "operationStartedAt", "2026-08-14T01:40:00", "2026 年 8 月 14 日，B-4 完成 BX-0814 批次切换。01:40 开始设备水洗，04:50 结束水洗；清洗废液累计转入末端调节池 286 m³。", "time", "Facility")
    add("D17", "B-4 车间", "operationEndedAt", "2026-08-14T04:50:00", "2026 年 8 月 14 日，B-4 完成 BX-0814 批次切换。01:40 开始设备水洗，04:50 结束水洗；清洗废液累计转入末端调节池 286 m³。", "time", "Facility")
    add("D17", "B-4 车间", "hasFacility", "末端调节池", "2026 年 8 月 14 日，B-4 完成 BX-0814 批次切换。01:40 开始设备水洗，04:50 结束水洗；清洗废液累计转入末端调节池 286 m³。", "entity", "Facility", "Facility")
    add("D18", "XV-17", "equipmentStatus", "关闭并铅封", "2026 年 8 月 15 日 09:20，维护人员完成管线外观、阀门井和排口护砌检查，未见渗漏、破损或旁路接管。XV-17 阀门铅封编号为 SEAL-0815-17。", "string", "Facility")
    add("D18", "FT-17", "equipmentStatus", "关阀后流量为 0 m³/h", "2026 年 8 月 14 日 06:25，XV-17 接收关闭指令并完成关阀。06:48，FT-17 瞬时流量读数降至 0 m³/h；07:05，AS-17 采样瓶封存。", "string", "Facility")
    add("D19", "O-09", "equipmentStatus", "P-1 正常，P-2 备用", "2026 年 8 月 14 日，P-1 累计运行 2 小时 42 分钟，耗电量为 151 kWh；P-2 累计运行时间为 0 分钟。07:10 检查格栅、湿井和溢流口，格栅截留杂物 2.1 kg。", "string", "PumpStation")
    add("D19", "O-09", "flowDuringWindow", "53", "2026 年 8 月 13 日，P-1 累计运行 3 小时 21 分钟，耗电量为 184 kWh；P-2 累计运行时间为 0 分钟。控制柜无过载、缺相或高液位报警。", "number", "PumpStation")
    add("D20", "A-03", "operationStartedAt", "2026-08-14T04:40:00", "2026 年 8 月 14 日，计划灌溉时段为 04:40—06:10，计划进水量为 118 m³；实际进水量为 116 m³。A-03 回水计划时段为 05:00—07:40。", "time", "AgriculturalDrain")
    add("D20", "A-03", "operationEndedAt", "2026-08-14T06:10:00", "2026 年 8 月 14 日，计划灌溉时段为 04:40—06:10，计划进水量为 118 m³；实际进水量为 116 m³。A-03 回水计划时段为 05:00—07:40。", "time", "AgriculturalDrain")
    for doc, date, bec, hhxg, excerpt in [
        ("D21", "2026-08-13", "9.6", "10.9", "04:00—14:00，R-BEC ADCP 断面平均流量为 9.6 m³/s，主槽平均流速为 1.28 m/s；R-HHXG ADCP 断面平均流量为 10.9 m³/s，主槽平均流速为 1.37 m/s。"),
        ("D22", "2026-08-14", "9.8", "11.2", "04:00—14:00，R-BEC ADCP 断面平均流量为 9.8 m³/s，主槽平均流速为 1.33 m/s；R-HHXG ADCP 断面平均流量为 11.2 m³/s，主槽平均流速为 1.45 m/s。"),
        ("D23", "2026-08-15", "9.4", "10.8", "04:00—14:00，R-BEC ADCP 断面平均流量为 9.4 m³/s，主槽平均流速为 1.22 m/s；R-HHXG ADCP 断面平均流量为 10.8 m³/s，主槽平均流速为 1.34 m/s。"),
    ]:
        for reach, value in [("R-BEC", bec), ("R-HHXG", hhxg)]:
            add(doc, f"RAW-HYDRO:{reach}:{date}", "meanFlow", value, excerpt, "number", "HydraulicSegment")
        add(doc, "R-BEC", "gateState", "常规开度", next(p for p in doc_text[doc].split("\n\n") if "分水闸开度" in p), "string", "RiverReach")
    add("D24", "E17-0813-0505", "sampleNH3N", "9.8", "E17-0813-0505 的 NH3-N 为 9.8 mg/L，TN 为 24.6 mg/L。S-BEC-0813-0600 的 NH3-N 为 0.83 mg/L，TN 为 2.50 mg/L。", "number", "WaterSample")
    add("D24", "S-BEC-0813-0600", "sampleNH3N", "0.83", "E17-0813-0505 的 NH3-N 为 9.8 mg/L，TN 为 24.6 mg/L。S-BEC-0813-0600 的 NH3-N 为 0.83 mg/L，TN 为 2.50 mg/L。", "number", "WaterSample")
    add("D25", "S-BEC-0815-0600", "sampleNH3N", "0.47", "S-BEC-0815-0600 的 NH3-N 为 0.47 mg/L，TN 为 1.61 mg/L；S-HHXG-0815-0600 的 NH3-N 为 0.82 mg/L，TN 为 2.40 mg/L。", "number", "WaterSample")
    add("D25", "S-HHXG-0815-0600", "sampleNH3N", "0.82", "S-BEC-0815-0600 的 NH3-N 为 0.47 mg/L，TN 为 1.61 mg/L；S-HHXG-0815-0600 的 NH3-N 为 0.82 mg/L，TN 为 2.40 mg/L。", "number", "WaterSample")
    for doc, date, excerpt in [("D26", "2026-08-13", "P-01 于 00:00、06:00、12:00、18:00 的累计降雨量均为 0.0 mm。日最高气温为 31.2 ℃，最低气温为 23.1 ℃。"), ("D27", "2026-08-14", "P-01 于 00:00、06:00、12:00、18:00 的累计降雨量均为 0.0 mm。日最高气温为 30.6 ℃，最低气温为 23.8 ℃。"), ("D28", "2026-08-15", "P-01 于 00:00、06:00、12:00、18:00 的累计降雨量均为 0.0 mm。日最高气温为 29.8 ℃，最低气温为 22.9 ℃.")]:
        if excerpt not in doc_text[doc]:
            excerpt = excerpt[:-1] + "。"
        add(doc, f"P-01:{date}", "rainfallDuringWindow", "0.0", excerpt, "number", "EnvironmentalEntity")
    for doc, excerpt in [("D29", "20:00，P-02 截流阀状态为关闭，雨水泵累计运行时间为 0 分钟。液位传感器读数为 0.31 m。"), ("D30", "20:00，P-02 截流阀状态为关闭，雨水泵累计运行时间为 0 分钟。液位传感器读数为 0.30 m。"), ("D31", "20:00，P-02 截流阀状态为关闭，雨水泵累计运行时间为 0 分钟。液位传感器读数为 0.29 m。")]:
        add(doc, "P-02", "equipmentStatus", "截流阀关闭，雨水泵未启动", excerpt, "string", "RainwaterOutlet")
    add("D32", "ACTION:BH-20260814-01:REPORT_R1", "actionAt", "2026-08-14T12:30:00", "12:30，园区环保值班员汇总自动站、人工复核样、排口运行、泵站、农业排水、水文和气象资料，形成事件阶段报告 BH-20260814-01-R1。", "time", "ResponseAction")
    add("D32", "ACTION:BH-20260814-01:REPORT_R1", "actionStatus", "阶段报告完成", "12:30，园区环保值班员汇总自动站、人工复核样、排口运行、泵站、农业排水、水文和气象资料，形成事件阶段报告 BH-20260814-01-R1。", "string", "ResponseAction")

    # Every factual document line receives a first-class, evidence-bearing
    # record node.  The manually modelled triples above remain the executable
    # layer for paths, timing and numeric comparisons; this layer guarantees
    # that operational details which are not part of those calculations (for
    # example work orders, device IDs, inspection findings and archive rules)
    # are still discoverable as graph facts instead of silently disappearing.
    def record_identifier_class(value: str) -> str:
        if value in {"NH3-N", "TN", "DO", "Chl-a"}:
            return "EnvironmentalIndicator"
        if re.fullmatch(r"(?:E17|O09|A03|S-BEC|S-HHXG)-\d{4}-\d{4}", value):
            return "WaterSample"
        if re.fullmatch(r"(?:XV|FT|AS|LT|Q|IV|IW|P)-[A-Za-z0-9-]+", value):
            return "Facility"
        return "RecordIdentifier"

    def record_mentions(line: str, doc_id: str) -> list[tuple[str, str]]:
        found = []
        # Existing graph entities take precedence over code-pattern fallbacks.
        for label, node in sorted(entities.items(), key=lambda item: len(item[0]), reverse=True):
            if label and label in line:
                found.append((label, next((p.get("class") for p in node.get("properties", []) if p.get("class")), "EnvironmentalEntity")))
        for token in re.findall(r"\b[A-Za-z][A-Za-z0-9]*(?:-[A-Za-z0-9]+)+\b", line):
            if not any(token == label for label, _ in found):
                found.append((token, record_identifier_class(token)))
        # These recurring facility and information-system nouns carry facts in
        # the active 16-document set and should be addressable directly.
        for label, class_id in [
            ("集水井", "Facility"), ("提升泵", "Facility"), ("末端调节池", "Facility"),
            ("厂内处理系统", "Facility"), ("设备清洗间", "Facility"), ("原料暂存区", "Facility"),
            ("反应釜", "Facility"), ("生化单元", "Facility"), ("综合监控平台", "EnvironmentalEntity"),
            ("园区环境管理档案室", "EnvironmentalEntity"), ("河道管理所", "EnvironmentalEntity"),
            ("实验室", "EnvironmentalEntity"), ("河道巡查组", "EnvironmentalEntity"),
            ("园区环保值班员", "EnvironmentalEntity"), ("企业环境管理员", "EnvironmentalEntity"),
        ]:
            if label in line and not any(label == item[0] for item in found):
                found.append((label, class_id))
        return found

    for doc_id, (filename, title, doc_type, text) in docs.items():
        document_node = f"DOC:{doc_id}"
        heading = next(line for line in text.splitlines() if line.startswith("#"))
        entity(document_node, "SourceDocument", doc_id)
        add(doc_id, document_node, "documentTitle", title, heading, "string", "SourceDocument")
        add(doc_id, document_node, "documentType", doc_type, heading, "string", "SourceDocument")
        for line_number, line in enumerate(text.splitlines(), start=1):
            line = line.strip()
            if not line or line.startswith("#") or line.startswith("| 日期") or re.fullmatch(r"\|[-| :]+", line):
                continue
            record_node = f"REC:{doc_id}:L{line_number}"
            record_kind = "table_row" if line.startswith("|") else "record_line"
            add(doc_id, document_node, "hasRecord", record_node, line, "entity", "SourceDocument", "RecordStatement")
            add(doc_id, record_node, "recordText", line, line, "string", "RecordStatement")
            add(doc_id, record_node, "recordLine", str(line_number), line, "number", "RecordStatement")
            add(doc_id, record_node, "recordKind", record_kind, line, "string", "RecordStatement")
            for mentioned, class_id in record_mentions(line, doc_id):
                add(doc_id, record_node, "mentions", mentioned, line, "entity", "RecordStatement", class_id)

    # The executable facts above are authored against the original factual
    # source text.  Publish an English record layer with the same IDs and
    # measurements, then localize labels, literal states, evidence snippets,
    # and source-document text as one coherent database release.
    published_docs = english_published_documents()

    entity_labels_en = {
        "滨河精细化工有限公司": "Binhe Fine Chemicals Co., Ltd.",
        "西部园区污水处理厂": "West Park Wastewater Treatment Plant",
        "老城区排水管理所": "Old Town Drainage Management Office",
        "农田水务站": "Agricultural Water Management Station",
        "滨河工业园运行管理中心": "Binhe Industrial Park Operations Center",
        "园区综合监控平台": "Park Integrated Monitoring Platform",
        "末端调节池": "Terminal Equalization Basin",
        "B-4 车间": "B-4 Process Workshop",
        "集水井": "Collection Sump", "提升泵": "Lift Pump", "厂内处理系统": "In-plant Treatment System",
        "设备清洗间": "Equipment Wash Room", "原料暂存区": "Raw-material Staging Area", "生化单元": "Biological Treatment Unit",
        "P-02 雨水提升井": "P-02 Stormwater Lift Well", "反应釜": "Reactor",
        "综合监控平台": "Integrated Monitoring Platform", "园区环境管理档案室": "Park Environmental Records Office",
        "河道管理所": "River Management Office", "实验室": "Laboratory", "河道巡查组": "River Inspection Team",
        "园区环保值班员": "Park Environmental Duty Officer", "企业环境管理员": "Enterprise Environmental Manager",
        "实验室值班人员": "Laboratory Duty Staff", "PROCEDURE:滨河水质异常调查": "PROCEDURE:Binhe Water-quality Anomaly Investigation",
        "O-09汇入口": "O-09 confluence", "O-09汇入口:2026-08-13": "O-09 confluence:2026-08-13",
        "O-09汇入口:2026-08-15": "O-09 confluence:2026-08-15",
    }
    literal_en = {
        "常规开度": "Normal opening", "无倒灌": "No backflow", "是": "Yes", "否": "No",
        "关闭并铅封": "Closed and sealed", "关阀后流量为 0 m³/h": "0 m³/h after valve closure",
        "截流阀关闭，雨水泵未启动": "Interception valve closed; stormwater pump not started",
        "P-1 正常，P-2 备用": "P-1 normal; P-2 standby", "校准完成": "Calibration complete",
        "阶段报告完成": "Stage report complete", "复测完成": "Follow-up monitoring complete",
        "氨氮异常提示": "NH3-N anomaly alert", "正常运行": "Operating normally",
        "无工业接管口": "No industrial connection point", "运行": "Operating", "关闭": "Closed",
        "关闭 XV-17": "Close XV-17", "排口混合水样": "Outlet mixed-water sample", "河道复核样": "River verification sample",
        "液位联动间歇运行": "Intermittent level-controlled operation", "设施留样": "Facility retained sample",
        "调节池工艺控制样": "Equalization-basin process-control sample", "轮灌回水": "Irrigation return water",
        "O-09 现场检查": "O-09 field inspection", "A-03 沟口检查": "A-03 drain-mouth inspection",
    }
    relation_label_by_id = {item["id"]: item["label"] for item in catalog["relations"] + catalog["attributes"]}

    def display_en(value: str) -> str:
        value = entity_labels_en.get(value, literal_en.get(value, value))
        return value.replace("O-09汇入口", "O-09 confluence")

    # Document records and edge attachment.
    document_rows = []
    for doc_id, (filename, title, doc_type, text) in published_docs.items():
        document_rows.append({"id": doc_id, "title": title, "type": doc_type, "date": "2026-08-13/2026-08-15", "chunks": [{"id": f"{doc_id}-C1", "text": text, "entities": [], "relations": []}], "source_filename": filename, "revision": VERSION})
    for doc in document_rows:
        doc_id = doc["id"]
        edges = [edge for edge in relations if edge["source_title"] == doc_file[doc_id]]
        linked = sorted({edge[key] for edge in edges for key in ("source", "target")})
        doc["chunks"][0]["relations"] = [edge["id"] for edge in edges]
        doc["chunks"][0]["entities"] = linked

    incoming, outgoing = Counter(edge["target"] for edge in relations), Counter(edge["source"] for edge in relations)
    for item in entities.values():
        item["in_degree"] = incoming[item["id"]]
        item["out_degree"] = outgoing[item["id"]]
        item["degree"] = item["in_degree"] + item["out_degree"]

    # Replace entity and literal labels consistently in the exposed graph.
    for item in entities.values():
        item["label"] = display_en(item["label"])
    record_texts: dict[str, list[str]] = {}
    for doc_id, (_, _, _, text) in published_docs.items():
        record_texts[doc_id] = [line.strip() for line in text.splitlines() if line.strip() and not line.startswith("#") and not line.startswith("|---")]
    record_cursor: dict[str, int] = Counter()
    for row in records:
        doc_id = Path(row["source_document"]).name.split("_")[0]
        row["subject"] = display_en(row["subject"])
        if row["object_type"] == "entity":
            row["object"] = display_en(row["object"])
        elif row["predicate"] == "documentTitle":
            row["object"] = published_docs[doc_id][1]
        elif row["predicate"] == "recordText":
            source_lines = record_texts.get(doc_id, [])
            cursor = record_cursor[doc_id]
            row["object"] = source_lines[min(cursor, len(source_lines) - 1)] if source_lines else "Operational record text"
            record_cursor[doc_id] += 1
        else:
            row["object"] = display_en(row["object"])
        row["evidence"] = f"{row['subject']} — {relation_label_by_id[row['predicate']]} — {row['object']}."
        row["evidence_locator"] = f"{doc_id}: published English record"
        row["extraction_rule"] = "uniview-v17-authored-english-corpus"
    for edge in relations:
        triple = next(record for record in records if record["triple_id"] == edge["triple_id"])
        edge["label"] = relation_label_by_id[edge["property"]]
        edge["evidence_text"] = triple["evidence"]

    graph = {
        "title": "Binhe Catchment Water-environment Investigation Knowledge Graph",
        "version": VERSION,
        "scope": f"{len(document_rows)} operational documents · {len(records)} facts",
        "note": "Automatic monitoring, facility operations, hydraulics, laboratory, weather, response, and procedure records; every fact retains a document source.",
        "ontology": [{"id": row["id"], "label": row["label"], "description": row["description"]} for row in catalog["atomic_classes"]],
        "documents": document_rows,
        "entities": list(entities.values()),
        "relations": relations,
        "triple_records": records,
        "ontology_catalog": catalog,
        "metrics": {"document_count": len(document_rows), "entity_count": len(entities), "triple_count": len(records), "relation_count": len(relations)},
        "synthetic_revision": {"id": VERSION, "scenario": "Binhe catchment three-day operations and water-quality anomaly investigation demonstration corpus", "effective_dates": list(DATES)},
    }
    return graph, schema, published_docs


def write_json(path: Path, value: object) -> None:
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    graph, schema, docs = build()
    CORPUS.mkdir(exist_ok=True)
    for existing in CORPUS.glob("D*.md"):
        existing.unlink()
    for _, (filename, _, _, text) in docs.items():
        (CORPUS / filename).write_text(text, encoding="utf-8")
    write_json(DATA / "demo10_graph.json", graph)
    write_json(DATA / "demo10_retrieval_schema.json", schema)
    write_json(DATA / "uniview_v14_manifest.json", {"version": VERSION, "documents": [{"id": key, "filename": value[0], "title": value[1]} for key, value in docs.items()], "metrics": graph["metrics"], "ontology": graph["ontology_catalog"]})
    print(json.dumps({"version": VERSION, "documents": len(graph["documents"]), "entities": len(graph["entities"]), "triples": len(graph["triple_records"]), "relations": len(graph["relations"])}, ensure_ascii=False))
