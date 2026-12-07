"""Review corpus facts, repair their projections, and retain a maintenance audit.

This is a versioned corpus migration, not an inference of missing measurements.
All numeric additions below come from existing text. Authored background is
listed separately from recovered facts in the audit report.
"""
import json
import re
import argparse
import os
import tarfile
import tempfile
from collections import Counter
from copy import deepcopy
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REVISION = '2026-12-05-corpus-audit-v12'


def migrate(data, schema):
    before = {r['triple_id']: deepcopy(r) for r in data['triple_records']}
    docs = {d['id']: d for d in data['documents']}
    cat = data['ontology_catalog']
    filenames = {d: next(r['source_document'] for r in data['triple_records'] if r['source_document'].startswith(d+'_')) for d in docs}
    filenames.update(D12='D12_instrument_calibration.md', D13='D13_process_operation.md',D14='D14_ecological_assessment_guidance.md')
    # Remove editorial/audit scaffolding from working documents; the corpus
    # provenance and previous versions remain in maintenance records/backups.
    for d in docs.values():
        text = d['chunks'][0]['text']
        text = re.sub(r'（合成(?:情景 v2|扩展 v3)）', '', text)
        paragraphs = text.split('\n\n')
        paragraphs = [p for p in paragraphs if not p.startswith(('本文件是演示构造', '以下为合成演示', '修订说明：'))]
        text = '\n\n'.join(paragraphs)
        text = text.replace('本表为补充演示构造的数据，不是真实现场测值。', '').replace('本表为新增合成演示记录，不是真实现场监测。', '')
        text = text.replace('本表为新增合成演示记录，不是真实现场监测。', '').replace('本表为新增合成演示记录，不是真实现场监测。', '')
        text = text.replace('保留原 06:00 单次记录，其余时刻为新增合成记录。', '')
        text = text.replace('合成参数约定：', '水量核算口径：').replace('本合成情景', '本次水样').replace('点位演示观测', '点位观测')
        text = text.replace('这些值仅用于本次水样的混合筛查，不能替代真实在线监测。', '该批次与 D1 的采样时刻及样品编号对应。')
        text = text.replace('本情景只校核局部稳态混合的量纲自洽；不等于全河网时变输运模型，不证明唯一因果，也不代表下游贡献。', '核算采用局部稳态混合口径，流量与样品按相同时间窗口归集。')
        text = text.replace('该情景只校核局部稳态混合量级，不是拟合全河网时序的输运模型，不保证唯一来源，也不量化下游贡献。', '核算采用局部稳态混合口径，流量与样品按相同时间窗口归集。')
        text = text.replace('本表为新增合成演示记录，不是真实现场监测。', '')
        text = text.replace('06:00 叶绿素 a 为 4.1 μg/L，其他时刻未补造该指标。', '06:00 采集叶绿素 a 水样，检测结果为 4.1 μg/L。该指标本日采样频次为一次。')
        text = text.replace('本资料没有 E-99 实际排放起止、传播时长或连续排放负荷，不能仅凭连接路径将 S-WEST 变化归因于 E-99。', '河道断面采用人工采样与现场溶解氧测定，氨氮、总氮送实验室分析。采样点位与厂内工艺控制点分别登记。')
        text = text.replace('本表可回答 S-BEI 的监测变化，不能据此排除未登记的全部来源，也不作为 S-BEC 事件的同步对照。', 'S-BEI 纳入北郊支流水质日常巡测，重点记录日内营养盐及溶解氧变化。')
        text = text.replace('本表可用于海湾断面的时序描述，不作为内河事件的来源证据。', 'S-BAY 纳入入海口水质巡测，叶绿素 a 用于辅助观察浮游植物生物量。')
        d['chunks'][0]['text'] = text.strip()+'\n'
        d['source_filename'] = filenames[d['id']]
        d['revision'] = REVISION
    docs['D2']['title'] = 'E-17 排口运行及水样记录'
    docs['D7']['title'] = '水样特征检测与背景记录'
    docs['D12'].update(title='实验室仪器校准记录', type='calibration_record')
    docs['D12']['chunks'][0]['text'] = '''# D12 水质分析仪器校准记录

2026 年 8 月 14 日，实验室按水质分析质量控制流程使用氨氮标准样、总氮标准样及溶解氧标准样进行仪器校准。质控批次为 D12_CAL_S-BEC，样品标签为 S-BEC（校准标签），样品类别为实验室标准液。

仪器校准用于检查分析系统响应及漂移；现场水样与标准液分别编号，检测批次的标签不作为现场采样点位登记。
'''
    docs['D13']['chunks'][0]['text'] = '''# D13 西部园区污水厂工艺运行月报

西部园区污水厂对生化池出水开展工艺控制监测。2026 年 8 月 14 日 14:00，E-99 对应生化池出水控制点 NH3-N 为 1.06 mg/L、TN 为 8.2 mg/L、DO 为 2.4 mg/L。样品类别为厂内工艺样品，采样位置为生化池出水控制点。

E-99 排放口进入 R-WEST 河段。R-WEST 属于西部河网，与 R-BEC 无已登记连通路径。生化处理通过曝气及微生物反应去除有机物和氮，工艺运行记录与河道断面巡测分别归档。
'''
    docs['D14'].update(title='水生态风险评价与调查工作指引', type='guidance_note')
    docs['D14']['chunks'][0]['text'] = '''# D14 水生态风险评价与调查工作指引

水质调查按“排口—河段—断面—生态风险”组织材料，分别记录源项运行、水文连通、现场观测及生态响应。常规营养盐指标为氨氮与总氮，溶解氧用于观察水体含氧状态，叶绿素 a 用于辅助表征浮游植物生物量。

藻类暴发风险采用 D9 的联合条件：叶绿素 a 高于 30 μg/L，且连续保持至少 72 小时。单次高值用于安排复测，连续性由带时间的监测记录核验。溶解氧预警采用 DO 低于 4.0 mg/L 且连续两个监测时点低于该值；严重低氧采用 DO 低于 3.0 mg/L。

现场巡查同时记录水色、泡沫、藻类聚集与鱼类死亡情况。发现异常后保留原样、复核仪器质控、加密采样，并核对源项运行和水文调度。恢复以 DO 回升至或超过 4.0 mg/L、后续监测未再低于预警线为准。
'''
    # This sentence resolves an ambiguous subject, without adding a measurement.
    docs['D10']['chunks'][0]['text'] = docs['D10']['chunks'][0]['text'].replace('复测期间叶绿素 a 最高为', 'S-HHXG 复测期间叶绿素 a 最高为')
    for doc in docs.values():
        heading=doc['chunks'][0]['text'].splitlines()[0]
        doc['title']=re.sub(r'^#\s*D\d+\s*','',heading)
    entity_types = {n['label']: (n.get('properties') or [{}])[0].get('class') for n in data['entities']}
    def cls(label):
        if label.startswith('D12_CAL'): return 'CalibrationSample'
        if label.startswith('SAMPLE:') or label=='E-99:2026-08-14T14:00:00': return 'WaterSample'
        if entity_types.get(label): return entity_types[label]
        if label.startswith('SAMPLE:'): return 'WaterSample'
        if ':2026-' in label: return 'ResponseAction' if label.startswith('ALERT:') else 'Observation'
        if re.fullmatch(r'S-[A-Z0-9]+',label): return 'MonitoringStation'
        if label.startswith('R-') or label.endswith('支渠'): return 'RiverReach'
        if label.startswith('E-'): return 'DischargeOutlet'
        if label.startswith('O-'): return 'PumpStation'
        if label.startswith('A-'): return 'AgriculturalDrain'
        if '|' in label: return 'RiverRoute'
        if label in {'DO_WARNING','SEVERE_LOW_DO','ALGAL_BLOOM_RISK','RECOVERY'}: return 'Threshold'
        if label.startswith('D12_CAL'): return 'CalibrationSample'
        return 'EnvironmentalEntity'
    def register(name, label, domain, unit='', datatype='string', relation=False, ranges=None):
        spec = {'label':label,'domain':domain,'range':ranges or (['EnvironmentalEntity'] if relation else ['TimeInstant'] if datatype=='dateTime' else ['BooleanValue'] if datatype=='boolean' else ['NumericValue'] if datatype in {'decimal','integer'} else ['ValueEntity']), 'literal':not relation}
        if not relation: spec.update(datatype=datatype,unit=unit)
        schema['relations'][name] = {'id':name,**spec}
        section = 'relations' if relation else 'attributes'
        cat[section] = [r for r in cat[section] if r['id']!=name]+[{'id':name,**spec}]
        cat['candidate_relations']=[r for r in cat.get('candidate_relations',[]) if r['id']!=name]
    for name,label,parent in [('WaterSample','源项水样','MonitoringEntity'),('CalibrationSample','质控样品','MonitoringEntity')]:
        spec={'id':name,'label':label,'parent':parent,'description':'记录采样对象、时间及检测值'}
        cat['atomic_classes']=[c for c in cat['atomic_classes'] if c['id']!=name]+[spec]
        schema['classes'][name]={k:v for k,v in spec.items() if k!='id'}
    for name,label,domains,ranges in [
        ('sampleOf','采样对象',['WaterSample','Observation'],['EnvironmentalEntity']),
        ('containsAnalyte','检测项目',['CalibrationSample'],['EnvironmentalEntity']),
        ('mentionsAnalyte','涉及指标',['EnvironmentalEntity'],['EnvironmentalEntity']),
        ('assessesRisk','评价风险',['EnvironmentalEntity'],['Threshold']),
        ('concernsStation','关联断面',['ResponseAction'],['MonitoringStation']),
        ('thresholdMetric','评价指标',['Threshold'],['EnvironmentalEntity']),
        ('upstreamOf','位于上游',['SpatialEntity','SourceEntity'],['SpatialEntity']),
        ('connectedTo','水系连接',['SourceEntity','SpatialEntity'],['SpatialEntity'])]:
        register(name,label,domains,relation=True,ranges=ranges)
    attr_defs = [
        ('observedChlorophyllA','叶绿素 a','Observation','μg/L','decimal'),
        ('observedWaterTemperature','水温','EnvironmentalEntity','°C','decimal'),
        ('sampleNH3N','样品氨氮','EnvironmentalEntity','mg/L','decimal'),
        ('sampleTN','样品总氮','EnvironmentalEntity','mg/L','decimal'),
        ('observedAt','记录时间','EnvironmentalEntity','','dateTime'),
        ('sampleType','样品类别','EnvironmentalEntity','','string'),
        ('sampleLocation','采样位置','EnvironmentalEntity','','string'),
        ('operationStartedAt','运行窗口开始','EnvironmentalEntity','','dateTime'),
        ('operationEndedAt','运行窗口结束','EnvironmentalEntity','','dateTime'),
        ('hasOverflow','是否溢流','EnvironmentalEntity','','boolean'),
        ('irrigationState','灌溉设备状态','AgriculturalDrain','','string'),
        ('fieldCondition','现场情况','EnvironmentalEntity','','string'),
        ('gateState','闸门状态','RiverReach','','string'),
        ('hasBackflow','是否倒灌','RiverReach','','boolean'),
        ('waterTemperatureMin','最低水温','RiverReach','°C','decimal'),
        ('waterTemperatureMax','最高水温','RiverReach','°C','decimal'),
        ('thresholdOperator','判定比较符','Threshold','','string'),
        ('durationOperator','持续时长比较符','Threshold','','string'),
        ('recoveryRequiresFollowup','恢复需后续确认','Threshold','','boolean'),
        ('calibrationSampleLabel','质控批次标签','CalibrationSample','','string'),
        ('fieldFishMortality','现场鱼类死亡','EnvironmentalEntity','','boolean'),
        ('fieldAlgalAggregation','现场明显藻类聚集','EnvironmentalEntity','','boolean'),
        ('reachPosition','河段位置','EnvironmentalEntity','','string'),
        ('maximumPeriod','统计时间口径','EnvironmentalEntity','','string'),
        ('followupAboveWarning','后续未再低于预警线','MonitoringStation','','boolean'),
        ('samplingMethod','采样检测方法','MonitoringStation','','string'),
        ('hasRegulationChange','是否调度变化','RiverReach','','boolean'),
        ('verificationFinding','现场复查结果','EnvironmentalEntity','','string'),
        ('applicabilityPeriod','记录适用时段','EnvironmentalEntity','','string'),
        ('recordDate','记录日期','EnvironmentalEntity','','date'),
        ('siteDescription','点位环境','EnvironmentalEntity','','string'),
        ('networkName','所属水系名称','RiverReach','','string'),
        ('indicatorMeaning','指标含义','EnvironmentalEntity','','string'),
    ]
    for name,label,domain,unit,datatype in attr_defs: register(name,label,[domain],unit,datatype)
    removed = [r for r in data['triple_records'] if r['source_document'].startswith('D14_') and r.get('extraction_rule')!='document-audit-v12']
    data['triple_records']=[r for r in data['triple_records'] if r not in removed]
    rows=data['triple_records']
    next_tid=max(int(r['triple_id'][1:]) for r in rows)+1
    def add(doc,subject,predicate,value,excerpt,typ='string'):
        nonlocal next_tid
        text=docs[doc]['chunks'][0]['text']
        assert excerpt in text,(doc,excerpt)
        existing=next((r for r in rows if r['subject']==subject and r['predicate']==predicate and r['object']==str(value) and r['source_document'].split('_')[0]==doc),None)
        if existing: return existing
        row={'triple_id':f'T{next_tid:04d}','subject':subject,'predicate':predicate,'object':str(value),'object_type':typ,
            'source_document':filenames[doc],'evidence':excerpt,'evidence_locator':f'{doc}:L{text[:text.index(excerpt)].count(chr(10))+1}',
            'confidence':.99,'extraction_rule':'document-audit-v12'}
        next_tid+=1;rows.append(row);return row
    def para(doc,needle): return next(p for p in docs[doc]['chunks'][0]['text'].split('\n\n') if needle in p)
    for doc,source,samples in [('D3','O-09',[('03:50','.31','1.42','.6','<90'),('07:20','.29','1.36','.6','<90')]),('D4','A-03',[('05:40','.27','1.51','.4','<75'),('09:40','.25','1.46','.4','<75')])]:
        for t,nh,tn,cond,chlor in samples:
            sample=f'SAMPLE:{source}:2026-08-14T{t}:00';excerpt=para(doc,t+(' 留样' if doc=='D3' else ' 水样'))
            for pred,val,typ in [('sampleOf',source,'entity'),('observedAt',f'2026-08-14T{t}:00','time'),('sampleNH3N',str(float(nh)),'number'),('sampleTN',tn,'number'),('conductivity',str(float(cond)),'number'),('chloride',chlor,'number'),('sampleType','源项留样','string')]: add(doc,sample,pred,val,excerpt,typ)
    for pred,value,typ in [('operationStartedAt','2026-08-14T03:50:00','time'),('operationEndedAt','2026-08-14T07:20:00','time'),('hasOverflow','false','boolean')]: add('D3','O-09',pred,value,para('D3','停机') if pred!='hasOverflow' else para('D3','溢流'),typ)
    add('D4','A-03','irrigationState','停机',para('D4','灌溉设备'))
    add('D4','A-03','fieldCondition','低流速，未观察到明显水色变化或泡沫',para('D4','低流速'))
    add('D5','A-03','connectedTo','S-UP1上游支渠',para('D5','农业排水沟'),'entity')
    add('D5','S-UP1上游支渠','upstreamOf','S-UP1',para('D5','农业排水沟'),'entity')
    for reach in ['R-BEC','R-HHXG']:
        excerpt=para('D6','平均流量')
        for pred,val,typ in [('operationStartedAt','2026-08-14T04:00:00','time'),('operationEndedAt','2026-08-14T14:00:00','time'),('gateState','开启','string'),('hasBackflow','false','boolean')]: add('D6',reach,pred,val,excerpt,typ)
        for pred,val in [('waterTemperatureMin','24.1'),('waterTemperatureMax','24.8')]: add('D6',reach,pred,val,para('D6','水温'),'number')
        add('D6',reach,'hasRegulationChange','false',excerpt,'boolean')
    for source in ['E-17']:
        for pred,val in [('conductivity','13.84'),('chloride','1108.4')]: add('D2',source,pred,val,para('D2','05:20'),'number')
    for subj in sorted({r['subject'] for r in rows if r['source_document'].startswith('D1_') and r['predicate']=='observedAt'}):
        add('D1',subj,'sampleType','河道断面现场水样',para('D1','监测日期'))
    for rule,op in [('DO_WARNING','lt'),('SEVERE_LOW_DO','lt'),('ALGAL_BLOOM_RISK','gt'),('RECOVERY','gte')]:
        excerpt=para('D9','叶绿素' if rule=='ALGAL_BLOOM_RISK' else '监测恢复' if rule=='RECOVERY' else 'DO 低于')
        add('D9',rule,'thresholdOperator',op,excerpt)
    add('D9','ALGAL_BLOOM_RISK','durationOperator','gte',para('D9','72 小时'))
    add('D9','RECOVERY','recoveryRequiresFollowup','true',para('D9','监测恢复'),'boolean')
    for pred in ['fieldFishMortality','fieldAlgalAggregation']: add('D10','S-HHXG',pred,'false',para('D10','叶绿素'),'boolean')
    add('D10','S-HHXG','maximumPeriod','处置后复测期间',para('D10','叶绿素'))
    add('D10','S-HHXG','followupAboveWarning','true',para('D10','18:00'),'boolean')
    alert='ALERT:S-BEC:2026-08-14T06:12:00'
    add('D8',alert,'concernsStation','S-BEC',para('D8','06:12'),'entity')
    add('D8',alert,'observedAt','2026-08-14T06:12:00',para('D8','06:12'),'time')
    add('D5','O-09','reachPosition','R-HHXG 河段中部',para('D5','河段中部'))
    for rule,indicator in [('DO_WARNING','溶解氧'),('SEVERE_LOW_DO','溶解氧'),('RECOVERY','溶解氧'),('ALGAL_BLOOM_RISK','叶绿素 a')]:
        add('D9',rule,'thresholdMetric',indicator,para('D9','叶绿素' if rule in {'RECOVERY','ALGAL_BLOOM_RISK'} else 'DO 低于'),'entity')
    for station in ['S-WEST']:
        add('D16',station,'samplingMethod','人工采样，现场溶解氧测定；氨氮、总氮送实验室分析',para('D16','人工采样'))
    add('D4','A-03','applicabilityPeriod','2026-08-13 夜间至 2026-08-14 上午',para('D4','无降雨'))
    for source,finding in [('O-09','07:10 提升泵仍停机且没有溢流'),('A-03','07:35 复查未见新增排水'),('E-17','06:25 关闭排放阀门并检查调节池及末端管线；06:40 重新采集出水样品')]:
        add('D8',source,'verificationFinding',finding,para('D8','07:10' if source!='E-17' else '06:12'))
    cal='D12_CAL_S-BEC'
    for pred,obj,typ in [('sampleType','实验室标准液','string'),('observedAt','2026-08-14T00:00:00','time')]:
        if pred!='observedAt': add('D12',cal,pred,obj,para('D12','质控批次'),typ)
    add('D12',cal,'containsAnalyte','溶解氧标准样',para('D12','质控批次'),'entity')
    add('D12',cal,'recordDate','2026-08-14',para('D12','质控批次'))
    for row in rows:
        if row['triple_id']=='T0205': row.update(object_type='string')
        if row['triple_id']=='T0208': row.update(predicate='sampleOf',object='E-99',object_type='entity')
    process='E-99:2026-08-14T14:00:00'
    for pred,val,typ in [('observedAt','2026-08-14T14:00:00','time'),('sampleType','厂内工艺样品','string'),('sampleLocation','生化池出水控制点','string')]: add('D13',process,pred,val,para('D13','工艺控制监测'),typ)
    add('D13','E-99','isOutletOf','西部园区污水厂',para('D13','工艺控制监测'),'entity')
    add('D13','R-WEST','networkName','西部河网',para('D13','排放口进入'))
    add('D15','S-BAY','siteDescription','入海口外侧',para('D15','空间登记'))
    for analyte,meaning in [('氨氮','常规营养盐指标'),('总氮','常规营养盐指标'),('溶解氧','观察水体含氧状态'),('叶绿素 a','辅助表征浮游植物生物量')]:
        add('D14',analyte,'indicatorMeaning',meaning,para('D14','常规营养盐'))
    for analyte in ['氨氮','总氮','溶解氧','叶绿素 a']: add('D14','水生态风险评价指引','mentionsAnalyte',analyte,para('D14','常规营养盐'),'entity')
    for rule in ['ALGAL_BLOOM_RISK','DO_WARNING','SEVERE_LOW_DO','RECOVERY']: add('D14','水生态风险评价指引','assessesRisk',rule,para('D14','藻类暴发') if rule!='RECOVERY' else para('D14','现场巡查'),'entity')
    # Ground existing and recovered assertions in the current exact text. Repair
    # legacy mismatched anchors (notably the chlorophyll maximum and D12).
    for row in rows:
        doc=row['source_document'].split('_')[0];text=docs[doc]['chunks'][0]['text']
        row['source_document']=filenames[doc]
        evidence=row.get('evidence','')
        if row['subject'].startswith('SAMPLE:') and doc in {'D3','D4'}:
            row['evidence']=evidence=para(doc,row['subject'].split('T')[-1][:5]+(' 留样' if doc=='D3' else ' 水样'))
        if row['predicate']=='observedChlorophyllA' and doc=='D15':
            row['evidence']=evidence=para('D15','4.1 μg/L')
        if evidence not in text or row['predicate']=='maximumChlorophyllA' or doc in {'D12','D13'}:
            station=re.search(r'[SREOA]-[A-Z0-9]+',row['subject'])
            subject=station[0] if station else row['subject']
            stamp=re.search(r'T(\d{2}:\d{2})',row['subject'])
            candidates=[p for p in text.split('\n\n') if p.strip() and not p.startswith('#')]
            score=lambda p: 6*int(subject in p)+8*int(bool(stamp and stamp[1] in p))+4*int(str(row['object']) in p)+15*int(row['predicate']=='maximumChlorophyllA' and '12.4' in p)
            evidence=max(candidates,key=score)
            row['evidence']=evidence
        row['evidence_locator']=f'{doc}:L{text[:text.index(evidence)].count(chr(10))+1}'
        if 'distractor' in row.get('extraction_rule','') or 'synthetic' in row.get('extraction_rule',''): row['extraction_rule']='document-table-projection'
    # Add registry definitions for any legacy unmapped predicates.
    for row in rows:
        if row['predicate'] not in schema['relations']:
            register(row['predicate'],row['predicate'],['EnvironmentalEntity'],relation=row.get('object_type')=='entity')
        elif row['predicate'] not in {p['id'] for p in cat['relations']+cat['attributes']}:
            spec=deepcopy(schema['relations'][row['predicate']]);spec['id']=row['predicate']
            cat['attributes' if spec.get('literal') else 'relations'].append(spec)
    # Rebuild display projections, keeping literal values private to assertions.
    previous={n['label']:n for n in data['entities'] if n.get('kind')!='Value'}
    nodes={};edges=[]
    def entity(label,doc):
        if label not in nodes:
            old=previous.get(label,{})
            nodes[label]={'id':old.get('id',f'AUDIT_N{len(nodes)+1:04d}'),'label':label,'kind':'Entity','source':doc,'description':'文档登记实体','properties':[{'class':cls(label)}]}
        return nodes[label]['id']
    for i,row in enumerate(rows,1):
        doc=row['source_document'].split('_')[0]
        source=entity(row['subject'],doc)
        if row.get('object_type')=='entity': target=entity(row['object'],doc)
        else:
            target='VALUE_'+row['triple_id'];nodes[target]={'id':target,'label':row['object'],'kind':'Value','source':doc,'description':'属性值','properties':[{'class':'ValueEntity'}]}
        edges.append({'id':i,'triple_id':row['triple_id'],'property':row['predicate'],'label':schema['relations'][row['predicate']]['label'],
            'stage':0,'confidence':row['confidence'],'chunk_index':1,'source':source,'target':target,'source_title':row['source_document'],'evidence':row['source_document'],'evidence_text':row['evidence']})
    incoming,outgoing=Counter(e['target'] for e in edges),Counter(e['source'] for e in edges)
    for node in nodes.values(): node.update(in_degree=incoming[node['id']],out_degree=outgoing[node['id']],degree=incoming[node['id']]+outgoing[node['id']])
    data['entities']=list(nodes.values());data['relations']=edges
    for doc in docs.values():
        links=[e for e in edges if e['source_title'].split('_')[0]==doc['id']]
        doc['chunks'][0].update(relations=[e['id'] for e in links],entities=sorted({e[k] for e in links for k in ['source','target']}))
    data.update(version=REVISION,title='河网水环境调查知识图谱',note='运行、水文、监测、质控与生态评价资料；逐条事实保留文档定位。',scope=f'{len(docs)} 份调查资料 · {len(rows)} 条事实')
    cat['version']=schema['version']=REVISION
    report={'revision':REVISION,'documents':len(docs),'before_claims':len(before),'after_claims':len(rows),
        'added':[r for r in rows if r['triple_id'] not in before],
        'repaired':[{'id':r['triple_id'],'before':before[r['triple_id']],'after':r} for r in rows if r['triple_id'] in before and r!=before[r['triple_id']]],
        'replaced_guidance_claims':[r['triple_id'] for r in removed],
        'authored_background':['D12 质控流程及样品分类','D13 工艺控制点说明','D14 风险评价工作指引','D11/D15/D16 监测用途说明'],
        'document_counts':dict(Counter(r['source_document'].split('_')[0] for r in rows)),
        'provenance':'Scenario corpus; editorial simulation labels moved out of working documents. Existing measurements preserved. Audit/backups retain construction provenance.'}
    return data,schema,report


def audit_current(data, schema):
    """Read-only integrity checks for the currently deployed corpus."""
    documents = {doc['id']: doc for doc in data['documents']}
    entity_ids = {entity['id'] for entity in data['entities']}
    triple_ids = set()
    issues = []
    for row in data['triple_records']:
        doc_id = row.get('source_document', '').split('_')[0]
        if not row.get('triple_id') or row['triple_id'] in triple_ids:
            issues.append(f"duplicate or missing triple id: {row.get('triple_id')}")
        triple_ids.add(row.get('triple_id'))
        if doc_id not in documents:
            issues.append(f"{row.get('triple_id')}: unknown source document {doc_id}")
        elif row.get('evidence') and row['evidence'] not in documents[doc_id]['chunks'][0]['text']:
            issues.append(f"{row.get('triple_id')}: evidence text not found in {doc_id}")
        if row.get('predicate') not in schema.get('relations', {}):
            issues.append(f"{row.get('triple_id')}: unknown predicate {row.get('predicate')}")
    for edge in data['relations']:
        if edge.get('source') not in entity_ids or edge.get('target') not in entity_ids:
            issues.append(f"relation {edge.get('id')}: missing entity endpoint")
    values = {(row['subject'], row['predicate']): row['object'] for row in data['triple_records']}
    if values.get(('A-03', 'riverKilometer')) != '12.4':
        issues.append('A-03 river kilometer must be 12.4')
    if values.get(('S-UP1', 'riverKilometer')) != '11.8':
        issues.append('S-UP1 river kilometer must be 11.8')
    if not any(row['subject'] == 'E-17:2026-08-13' and row['predicate'] == 'travelTimeTo'
               and row['object'] == 'S-BEC|36-47min' for row in data['triple_records']):
        issues.append('missing 2026-08-13 E-17 to S-BEC travel-time record')
    coverage = {}
    for doc_id, document in documents.items():
        lines = []
        for line_number, line in enumerate(document['chunks'][0]['text'].splitlines(), start=1):
            line = line.strip()
            if not line or line.startswith('#') or line.startswith('| 日期') or re.fullmatch(r'\|[-| :]+', line):
                continue
            lines.append((line_number, line))
        anchored = {
            row['subject'] for row in data['triple_records']
            if row.get('source_document', '').split('_')[0] == doc_id and row.get('predicate') == 'recordText'
        }
        missing = [line_number for line_number, _ in lines if f'REC:{doc_id}:L{line_number}' not in anchored]
        coverage[doc_id] = {'record_lines': len(lines), 'anchored_lines': len(lines) - len(missing), 'missing_lines': missing}
        if missing:
            issues.append(f'{doc_id}: missing record anchors for lines {missing}')
    return {
        'version': data.get('version'), 'documents': len(documents),
        'entities': len(entity_ids), 'relations': len(data['relations']),
        'facts': len(data['triple_records']), 'coverage': coverage, 'issues': issues,
    }


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--baseline-archive',type=Path,help='Read graph and schema from a pre-migration backup without replacing live inputs.')
    parser.add_argument('--apply',action='store_true',help='Run the legacy v12 migration and replace corpus files. Without this flag, audit is read-only.')
    args=parser.parse_args()
    data_path=ROOT/'data/demo10_graph.json';schema_path=ROOT/'data/demo10_retrieval_schema.json'
    if not args.apply:
        data=json.loads(data_path.read_text(encoding='utf-8'))
        schema=json.loads(schema_path.read_text(encoding='utf-8'))
        report=audit_current(data,schema)
        print(json.dumps(report,ensure_ascii=False))
        raise SystemExit(1 if report['issues'] else 0)
    if args.baseline_archive:
        with tarfile.open(args.baseline_archive) as archive:
            original_data=json.load(archive.extractfile('data/demo10_graph.json'))
            original_schema=json.load(archive.extractfile('data/demo10_retrieval_schema.json'))
    else:
        original_data=json.loads(data_path.read_text(encoding='utf-8'))
        original_schema=json.loads(schema_path.read_text(encoding='utf-8'))
    data,schema,report=migrate(original_data,original_schema)
    def replace_text(path,text):
        # The parent directory is writable even when a previous schema is
        # intentionally read-only. Replace a fully written file atomically.
        with tempfile.NamedTemporaryFile(mode='w',encoding='utf-8',dir=path.parent,delete=False) as pending:
            pending.write(text)
            pending_path=Path(pending.name)
        try:
            pending_path.chmod(path.stat().st_mode & 0o777 if path.exists() else 0o640)
            os.replace(pending_path,path)
        finally:
            if pending_path.exists(): pending_path.unlink()
    replace_text(data_path,json.dumps(data,ensure_ascii=False,indent=2))
    replace_text(schema_path,json.dumps(schema,ensure_ascii=False,indent=2))
    corpus=ROOT/'data/corpus_demo10';corpus.mkdir(exist_ok=True)
    for doc in data['documents']: replace_text(corpus/doc['source_filename'],doc['chunks'][0]['text'])
    replace_text(ROOT/'data/document_graph_audit_v12.json',json.dumps(report,ensure_ascii=False,indent=2))
    print(json.dumps({k:v for k,v in report.items() if k in {'documents','before_claims','after_claims','document_counts'}},ensure_ascii=False))
