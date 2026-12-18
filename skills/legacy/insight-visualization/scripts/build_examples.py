from pathlib import Path
import json, random, math, copy
BASE=Path(__file__).resolve().parents[1]
P=BASE/'examples';P.mkdir(exist_ok=True)
def save(path,d):path.write_text(json.dumps(d,ensure_ascii=False,indent=2),encoding='utf-8')
registry=[];groups=[]
def group(id,title,intro):
 g=dict(id=id,title=title,intro=intro,components=[]);groups.append(g);return g
def add(g,k,name,use,guard,impl,title,d,caption,wide=False):
 registry.append(dict(id=k,name=name,group=g['id'],implementation=impl,use=use,guard=guard,required_data=list(d),expert_notes='依据任务选择；研究范围与证据等级不可由图表提升。'))
 g['components'].append(dict(id='DEMO-'+k,kind=k,title=title,caption=caption,status='synthetic',refs=[],data=d,wide=wide))
def s(l,v):return dict(label=l,values=v)
def pt(l,x,y,size=None):return dict(label=l,x=x,y=y,**({'size':size} if size is not None else {}))
def it(l,detail,**kw):return dict(label=l,detail=detail,**kw)
def metric(v,l,detail):return dict(value=v,label=l,detail=detail)
g=group('G01','数量与对比','比较对象、变化差异和目标差距。数值轴、单位与基线应明确。')
add(g,'bar','横向条形图','离散类别排名或绝对量比较','单位、分母不一致时不直接比较','plotly','不同问题的样本记录量',dict(labels=['可靠性','交互','包装','维护'],values=[156,89,45,24],unit='条'),'样本记录数；非发生率。')
add(g,'grouped_bar','分组柱状图','同一类别多组同期数据对照','组间口径必须一致，独立调查不可假装同一序列','plotly','两个观察期的三项测量',dict(labels=['指标A','指标B','指标C'],series=[s('基期',[24,36,15]),s('本期',[32,28,21])],unit='%'),'每组使用同一测量定义。')
add(g,'lollipop','棒棒糖图','多类别单指标的稀疏比较','不是趋势图，不编码不明精度','plotly','各项检验的完成数',dict(labels=['项目A','项目B','项目C','项目D','项目E'],values=[26,20,17,11,7],unit='项'),'各项目口径一致。')
add(g,'dumbbell','哑铃图','同一对象的前后值、两组值对照','不是同一对象或可比组时禁用','plotly','同一批项目的前后对比',dict(labels=['项目A','项目B','项目C','项目D'],start=[34,48,29,62],end=[48,42,53,69],periods=['第一轮','第二轮'],unit='%'),'圆点和菱形表示两期。')
add(g,'slope','坡度图','两个离散观察点的方向差异','只能表示两点，不补造期间趋势','plotly','两次核验中各项指标的变化',dict(labels=['类别A','类别B','类别C','类别D'],start=[34,48,29,62],end=[48,42,53,69],periods=['第一轮','第二轮'],unit='%'),'线段连接同一对象的两次测量。')
add(g,'bullet','子弹图','实际量与事先设定目标对照','目标不能当实际，不能任意设置阈值','plotly','验证任务完成度与计划',dict(labels=['核验A','核验B','核验C'],actual=[62,85,38],target=[80,80,70],unit='项'),'深色条为实测，浅色背景与刻度为目标。')
add(g,'pareto','帕累托图','互斥问题类别的累计贡献','类别重叠或存在未计量类别时不能视作完整总体','plotly','样本问题的累计构成',dict(labels=['问题A','问题B','问题C','问题D','问题E'],values=[45,27,14,9,5],unit='条'),'累计占比以示例100条互斥记录为分母。')
g=group('G02','时间与演化','描述已观测的序列、范围、计划与事件时点；不得拼接异口径曲线。')
add(g,'line','多序列折线图','同口径连续时间序列','缺失不能默认为零；不连接缺失点','plotly','连续月度指标及缺测',dict(labels=['2026-01','2026-02','2026-03','2026-04','2026-05','2026-06'],series=[s('指标A',[23,26,25,31,None,35]),s('指标B',[28,27,25,24,25,23])],unit='%'),'示例含缺测点，不进行插值。')
add(g,'area','面积图','单个非负量随时间变化','非可加的多系列不要叠面积','plotly','月度检验数量',dict(labels=['1月','2月','3月','4月','5月','6月'],series=[s('检验数',[38,52,47,70,66,87])],unit='件'),'面积从零起，表示同一数量指标。')
add(g,'stacked_area','堆积面积图','可加类别随时间的总量和结构','重叠人群、非互斥分类不可堆叠','plotly','不同互斥分类的月度总量',dict(labels=['1月','2月','3月','4月','5月'],series=[s('A',[20,25,24,27,30]),s('B',[12,13,16,19,21]),s('C',[10,11,12,11,12])],unit='件',denominator='同一月全部已分类记录'),'各类别互斥且完整。')
add(g,'indexed_line','指数化趋势图','消除绝对量差异、比较相对演化','基期须可比且为正；不能解释为绝对规模','plotly','两种指标相对首期的变化',dict(labels=['首期','第2期','第3期','第4期','第5期'],series=[s('A',[12,13,15,18,19]),s('B',[50,53,54,52,56])],unit='指数'),'两序列分别以首期为100，保留原值。')
add(g,'band_line','区间带趋势图','估计值与置信区间、测量区间','区间类型、测法不同或缺失时不得混画','plotly','估计量与95%区间示意',dict(labels=['一期','二期','三期','四期','五期'],values=[12,15,14,18,21],lower=[9,11,10,14,17],upper=[15,19,18,22,25],interval_label='示例95%区间',unit='%'),'区间为合成示意，不是实测置信区间。')
add(g,'timeline','事件时间轴','法规、技术事件、代际发布与生效时间','公告、生效、实施和计划必须区别','native','一个制度变更的时间节点',dict(items=[dict(date='2026-01-10',label='公告',detail='规则草案公开。'),dict(date='2026-04-01',label='发布',detail='最终文本公布。'),dict(date='2026-10-01',label='适用',detail='进入适用期。')]),'事件示例；不是实际法规。')
add(g,'gantt','甘特图','有明确起止的项目阶段与交叉关系','不把计划表示成实际完成','plotly','三项验证活动的计划窗口',dict(items=[dict(label='样本准备',start='2027-01-04',end='2027-01-12'),dict(label='第一轮测试',start='2027-01-12',end='2027-02-02'),dict(label='复核与复测',start='2027-01-27',end='2027-02-15')]),'示例计划窗口，起止日期为输入。')
g=group('G03','结构与构成','在明确整体、互斥类别或真实流量的前提下研究结构。')
add(g,'stacked_bar','堆积柱状图','互斥子类的总量与贡献','类别重叠时禁用','plotly','三个地区的构成总量',dict(labels=['地区A','地区B','地区C'],series=[s('类别1',[40,30,22]),s('类别2',[25,40,20]),s('类别3',[14,10,15])],unit='件',denominator='各地区完整分类记录'),'各地分别加总。')
add(g,'percent_stacked','百分比堆积图','各自完整分母下的构成比较','不能把非互斥选择归一成100%','plotly','各地区相对构成差异',dict(labels=['地区A','地区B','地区C'],series=[s('类别1',[40,30,22]),s('类别2',[25,40,20]),s('类别3',[14,10,15])],unit='%',denominator='各地区完整且互斥的记录'),'从原始计数分别计算占比。')
add(g,'donut','环形图','单个整体的少量互斥类别','高维、重叠类别或总体未知时禁用','plotly','单一观察总体的构成',dict(labels=['类别A','类别B','类别C','其他'],values=[47,28,16,9],denominator='完整100条记录',unit='条'),'各类别总和为100。')
hierarchy=dict(labels=['全部','A','B','A1','A2','B1','B2'],ids=['root','a','b','a1','a2','b1','b2'],parents=['','root','root','a','a','b','b'],values=[100,60,40,38,22,26,14],unit='件',denominator='100件互斥对象')
add(g,'treemap','矩形树图','多层级规模和细分面积','父级与子级不能重复加总','plotly','按两层结构呈现样本构成',copy.deepcopy(hierarchy),'可点击层级；父值等于子值之和。')
add(g,'sunburst','旭日图','层级结构与整体比例','不适合大量长标签或缺失父子关系','plotly','同一层级结构的径向视图',copy.deepcopy(hierarchy),'可钻取类别；同一总体。')
add(g,'waterfall','瀑布图','从基期到期末的已核实增减贡献','差值不代表因果；总量必须可对账','plotly','基期总量到期末的分项变化',dict(labels=['基期','增加A','减少B','增加C','期末'],values=[100,28,-14,9,0],measure=['absolute','relative','relative','relative','total'],unit='件'),'期末合计由100+28−14+9计算。')
add(g,'sankey','桑基流向图','同一单位的真实流向和分流','不能从两个独立横截面推断个体迁移','plotly','100项同批记录的后续分流',dict(labels=['初始队列','已核验','未核验','保留','退出'],source=[0,0,1,1],target=[1,2,3,4],values=[70,30,52,18],unit='项',denominator='同一批100项记录'),'真实流向才允许箭头；此处为合成示例。',True)
add(g,'funnel','漏斗图','同一队列逐步筛选或留存','不同分母、非嵌套阶段禁止作为转化漏斗','plotly','研究证据从召回到复核',dict(labels=['召回','去重','直接证据','独立复核'],values=[500,410,126,56],unit='条',denominator='同一批召回记录'),'下一级是上一级子集。')
g=group('G04','分布与不确定性','展示样本本身、变异与统计不确定性；均值不能替代分布。')
a=[12,13,13,14,14,15,15,15,16,17,17,19,21,22,25,27,30,34];b=[9,10,12,13,13,14,15,16,17,18,19,20,22,23,24,29,32,39]
add(g,'histogram','直方图','连续变量的样本频数分布','仅有均值或组均值不能重建分布','plotly','原始检验耗时的频数',dict(samples=[s('批次A',a),s('批次B',b)],bins=dict(start=5,end=45,size=5),x_label='耗时（分钟）',unit='件'),'两个示例批次使用相同组距。')
add(g,'box','箱线图','中位数、四分位和离群观察','不代表全部分布形态，小样本应列原值','plotly','两个批次的离散程度',dict(samples=[s('批次A',a),s('批次B',b)],unit='分钟'),'原始18+18条样本；离群点不是自动无效。')
add(g,'violin','小提琴图','连续分布形态及密度','小样本密度不可靠，必须展示原值与n','plotly','样本密度及离散特征',dict(samples=[s('批次A',a),s('批次B',b)],unit='分钟'),'教学样本；密度估计受平滑参数影响。')
add(g,'ecdf','经验累积分布图','无需分箱的比例阈值判断','不是概率模型，也不是未观察总体的CDF','plotly','一定耗时以内完成的样本比例',dict(samples=[s('批次A',a),s('批次B',b)],x_label='耗时（分钟）',unit='%'),'直接由原始样本排序计算。')
add(g,'interval','区间估计图／森林图','估计值与上下限的对照','不同区间含义、估计量或研究对象不可直接合并','plotly','四项测量的估计及区间',dict(labels=['测量A','测量B','测量C','测量D'],values=[.82,.96,1.13,1.04],lower=[.69,.83,.91,.88],upper=[.95,1.09,1.35,1.20],interval_label='示例95%置信区间',unit='比值'),'不自动做合并效应估计。')
g=group('G05','交叉维度与关联','将多变量关系、关联、分群与多维比较表达为可读图。')
pts=[pt('组A',12,29,30),pt('组B',18,37,55),pt('组C',25,27,22),pt('组D',31,48,80),pt('组E',37,41,60),pt('组F',43,56,95)]
add(g,'scatter','散点图','同一观察单位的两个数值关系','不能将边际汇总伪造成联合样本；关联不是因果','plotly','两个联测变量的关系',dict(points=pts,x_label='指标X',y_label='指标Y'),'每点是一个同源观察单位。')
add(g,'bubble','气泡图','增加一个非负的规模维度','气泡面积对应规模，不以半径编码；缺值不可填0','plotly','两指标与样本规模',dict(points=pts,x_label='指标X',y_label='指标Y',size_label='样本数'),'圆面积表示示例样本数。')
add(g,'heatmap','交叉热力矩阵','多维交叉表、CTQ×任务、群体差异','单元必须使用相同尺度，缺失保留未知','plotly','类别×评价维度的联测表',dict(columns=['维度A','维度B','维度C','维度D'],rows=['组1','组2','组3','组4'],values=[[73,42,56,27],[40,68,49,33],[35,53,76,None],[29,34,51,81]],unit='%'),'缺失单元不填零。')
add(g,'correlation','相关矩阵','同一数据集变量相关性','相关不等于因果；注明方法、样本和缺失处理','plotly','四个变量的相关性示意',dict(columns=['变量A','变量B','变量C','变量D'],rows=['变量A','变量B','变量C','变量D'],values=[[1,.65,-.3,.08],[.65,1,-.22,.21],[-.3,-.22,1,-.48],[.08,.21,-.48,1]],method='示例Pearson相关；构造矩阵'),'合成相关系数仅演示表达。')
add(g,'quadrant','二维象限图','可解释阈值划分的任务优先级','阈值必须事先明确；不可伪造评分','plotly','两个测量维度下的研究对象',dict(points=pts,x_label='影响量测量',y_label='证据完整度',x_cut=27,y_cut=40,threshold_basis='示例预设阈值'),'分界线为示例预设，不是统计推断。')
g=group('G06','系统与因果关系','将产品、技术与机制研究的结构证据放在主体，而非用文字堆叠。')
add(g,'flow','分阶段过程图','顺序明确的流程、旅程与任务链','观察顺序不能自动变成因果关系','native','从现象到验证的研究流程',dict(steps=['观察现象','提出解释','寻找反证','独立验证']),'步骤关系仅为研究流程。')
add(g,'causal_dag','因果 DAG 与边证据','有明确节点、边、方向及验证状态的竞争机理','不能把推断边包装成已证实机理；不允许环','native','结构问题的两条竞争解释',dict(nodes=[dict(id='a',label='外部扰动',level=0),dict(id='b',label='连接松动',level=1),dict(id='c',label='检测偏差',level=1),dict(id='d',label='异常反馈',level=2)],edges=[{'from':'a','to':'b','label':'可能引起','status':'待验证'},{'from':'a','to':'c','label':'可能引起','status':'待验证'},{'from':'b','to':'d','label':'解释路径1','status':'待验证'},{'from':'c','to':'d','label':'解释路径2','status':'待验证'}]),'全部边为合成假设；不是实际工程结论。',True)
add(g,'tree','可展开技术树','组件、技术原理、路线与证据的层级','不能将多父节点网络强制变成单父树而丢边','native','系统分解与候选技术路线',dict(root=dict(label='设备系统',detail='仅演示技术树层级',children=[dict(label='机械系统',children=[dict(label='连接界面',children=[dict(label='路线A',detail='证据定位：示例；待验证'),dict(label='路线B',detail='证据定位：示例；待验证')]),dict(label='外壳',detail='示例子系统')]),dict(label='感知系统',children=[dict(label='测量',detail='示例子系统'),dict(label='诊断',detail='示例子系统')])])),'可展开/收起；叶子包含证据和边界。',True)
add(g,'architecture','分层系统架构图','模块、系统层、接口与层级关系','不表示未证实的具体功能连接','native','研究智能体的分层架构',dict(layers=[dict(label='输入层',items=['原始记录','产品说明','调查数据']),dict(label='处理层',items=['对象归一','证据核验','分析']),dict(label='输出层',items=['研究卡','独立底稿','交接接口'])]),'同层模块不代表彼此互连。')
add(g,'fishbone','竞争原因鱼骨图','多个原因族共同解释待诊断现象','候选原因不代表根因；保留验证状态','native','测量结果偏离的竞争原因',dict(effect='重复测量结果不一致',branches=[dict(label='仪器',causes=['校准','量程'],status='待验证'),dict(label='样本',causes=['批次差异','状态差异'],status='待验证'),dict(label='环境',causes=['温度','湿度'],status='待验证'),dict(label='操作',causes=['时间窗口','读数方法'],status='待验证')]),'所有候选原因需要独立证据。',True)
g=group('G07','研究卡与证据','面向专家结论的成套证据模块，将数字、行为、反例与适用边界组合。')
add(g,'kpi','核心指标组','少量关键事实、样本数量和变化','单个大数字不能脱离单位、时间和分母','native','本轮检验的关键指标',dict(items=[metric('1,240','记录数','示例观察记录'),metric('68%','有效记录比例','同一示例分母'),metric('3类','主要问题','互斥分类')] ),'示例指标，非研究结果。')
add(g,'pairs','前后数值对照','一个事实的前后比较及变化单位','分母、时间或定义不同不能计算变化率','native','前后两次测量的差别',dict(items=[dict(label='检验完成比例',start=54,end=71,start_label='第一轮',end_label='第二轮',unit='%',delta='+17个百分点')]),'前后定义一致。')
add(g,'evidence_chain','证据链卡','每条证据证明什么及未证明什么','转述同源数据不算独立验证','native','两份证据如何支撑一个判断',dict(items=[dict(label='记录E1',observation='同批测试中出现重复偏差。',supports='现象可复现。',limit='尚未确认原因。',source='合成示例E1'),dict(label='记录E2',observation='更换测量装置后偏差仍存在。',supports='削弱单一仪器解释。',limit='无法排除环境和样本因素。',source='合成示例E2')]),'每条证据必须标明其论证作用。')
add(g,'demand_card','产品需求卡','用户任务、场景、已有满足、行为与价值','不可把研究方法当需求；未证实价值不能包装成高价值','native','用户希望清楚知道设备是否处于安全状态',dict(need='设备出现非预期异常时，能够确认是否应该停止操作。',metrics=[metric('8/12','候选记录直接涉及','构造样本'),metric('3条','实际停止操作','构造行为记录')],context='设备遭遇异常后。',behavior='用户停止操作并寻求核验。',gap='当前信息不足以独立判断安全状态。',judgment='需要进一步独立测试；影响范围未知。'),'整张卡为合成教学案例。',True)
add(g,'trend_card','趋势研究卡','外部变化、目标响应、竞争解释、证伪','外部信号不等于目标行业已响应','native','制度变化与实际结果必须分别验证',dict(claim='规则变化之后，实际任务完成度未必同步改变。',metrics=[metric('2个','观察节点','合成样本'),metric('1项','待验证中间变量','合成样本')],external='制度引入新的评价要求。',response='任务完成情况尚待观察。',rival='经济成本和流程障碍可能限制效果。',test='比较同口径行为结果与实际负担。'),'合成趋势结构示例。',True)
add(g,'case_compare','并列案例对照','不同案例的可比较特点和边界','个案不可当均值；不要选择性展示支持案例','native','两类实际结果应并列研究',dict(items=[it('案例A','异常得到解决。',basis='示例反例：已有满足'),it('案例B','尝试处理后仍未解决。',basis='示例支持：剩余缺口')]),'示例强调正反案例。')
add(g,'checklist','检查清单','运行验收、字段检查和任务列表','列入清单不代表完成；状态应有回执','native','报告发布前应核验的事项',dict(items=['口径与分母','来源与原始定位','竞争解释','实际渲染和可读性']),'仅展示验收项目。')
add(g,'table','精确对照表','原始数字、属性、条件及多字段','数据规模过大应折叠、分页或提供底表','native','三项观察的范围与证据',dict(headers=['对象','样本数','直接证据','范围'],rows=[['A',40,24,'区域1'],['B',32,18,'区域1'],['C',25,12,'区域2']]),'原始计数便于精确比较。')
g=group('G08','战略与研发规划','研究阶段、资源、成熟度与实验验证；不得将计划、主观评分混同实测。')
add(g,'roadmap','研发路线图','阶段、依赖与验收里程碑','计划与完成状态必须分开','native','由证据核验推进到验证',dict(items=[dict(date='阶段1 · 计划',label='确认测量条件',detail='验收：重复性合格。'),dict(date='阶段2 · 计划',label='执行对照验证',detail='验收：预设指标达到判别要求。'),dict(date='阶段3 · 计划',label='独立复核',detail='验收：保留原始记录及结论。')],dependency='阶段2依赖阶段1；阶段3依赖数据完整。'),'合成研究计划，不代表已完成。')
add(g,'maturity','技术成熟度矩阵','按复现、验证、量产等维度保留证据等级','未知不可填0；主观评分必须有等级定义','native','四项技术候选的分维成熟度',dict(rows=['路线A','路线B','路线C','路线D'],columns=['复现','独立验证','工艺确认','量产证据'],values=[[3,2,1,None],[3,3,2,1],[2,1,None,None],[1,2,1,None]],scale=[0,4]),'示例序数等级0–4，未知不算0。')
add(g,'resource','资源分配结构','同口径预算、时间或投入结构','不从公开表述推断内部资源；区分计划和实际','native','验证项目的计划工时分配',dict(items=[dict(label='样本准备',value=20,basis='合成计划'),dict(label='独立测试',value=50,basis='合成计划'),dict(label='复核分析',value=30,basis='合成计划')],unit='工时'),'同口径计划工时，不代表实际资源。')
add(g,'experiment_matrix','实验设计矩阵','因素、水平和对照组设计','设计参数不是实测结果；不得推断因果已验证','native','三因素对照实验示意',dict(rows=['组A','组B','组C','组D'],columns=['因素1','因素2','因素3'],values=[[0,0,0],[1,0,1],[0,1,1],[1,1,0]],scale=[0,1]),'0/1为示例因素水平，不代表测量结果。')
add(g,'decision_matrix','多准则决策矩阵','不同方案的分项量化与保留未知','不得用无依据权重求伪精确总分','native','候选研究方向的分项比较',dict(rows=['方向A','方向B','方向C'],columns=['证据完整度','可验证性','重复性','资源可得'],values=[[4,3,2,None],[3,4,3,2],[2,2,4,3]],scale=[0,4]),'教学评分0–4，未自动合成总分。')
# Specialist modules added to existing families; no new fake industry observations.
g=groups[1]
add(g,'small_multiples','同轴小多图','多个同口径对象的趋势分别展示','各图必须使用同轴范围和同一单位；不同时间不得强行对齐','plotly','三个对象在同一尺度下的时间变化',dict(labels=['一期','二期','三期','四期','五期'],series=[s('A',[25,32,31,36,35]),s('B',[26,24,23,22,18]),s('C',[32,31,34,35,38])],unit='件',comparison_basis='同一测量与时间口径'),'各子图共用纵轴范围及时间轴。',True)
from datetime import date,timedelta
start=date(2026,1,1);ds=[(start+timedelta(days=i)).isoformat() for i in range(70) if i%13!=0];vals=[(i*7)%11 for i in range(len(ds))]
add(g,'calendar_heatmap','日历热力图','每日记录密度和周期性变化','缺日不能填零；非日级数据不应假造日级值','plotly','日级记录数量与周期',dict(dates=ds,values=vals,unit='条'),'未观察日期留空；合成日历数据。',True)
g=groups[3]
add(g,'control_chart','过程控制图','检验过程的时间漂移与预定控制限','控制限需独立基线或明确标准，不能任意设定','plotly','过程测量与给定控制限',dict(labels=[str(i+1) for i in range(14)],values=[50.2,49.7,50.8,51.3,50.5,49.9,50.7,50.1,51.1,52.5,50.6,49.6,48.9,50.3],lower=48,center=50,upper=52,limit_basis='示例预设控制限；未估算真实过程能力',unit='单位'),'越限点仅用于示例检测；控制限非规格限。')
add(g,'contour','温场／等高线图','空间网格测量或仿真场的可视化','须提供原始坐标和矩阵；插值不是实测，禁用仅均值数据','plotly','合成二维温度场',dict(x=[0,1,2,3,4,5],y=[0,1,2,3,4],values=[[38,44,53,54,46,38],[47,58,75,80,59,45],[49,67,92,98,65,50],[44,59,77,80,55,43],[37,45,55,56,45,37]],unit='°C',x_label='x (mm)',y_label='y (mm)',grid_basis='示例完整矩形测量网格；绘图插值'),'演示温场，不是真实测量；等高线为网格插值。',True)
g=groups[4]
add(g,'radar','多维雷达图','同尺度、方向一致的多维能力对照','指标未归一、权重或方向不一致时不要使用；面积非总分','plotly','多个明确同尺度的能力维度',dict(labels=['复现','证据','稳定性','可测量','资源'],series=[s('方案A',[78,65,80,52,69]),s('方案B',[61,84,69,77,55])],scale_basis='合成归一尺度0–100；越高越充分'),'各维示例归一化；不以面积作为综合评分。')
add(g,'parallel_coordinates','平行坐标对照图','多因素联测的剖面及差异','须提供各轴真实量纲及声明范围；不解释为因果','plotly','三种样本的多维实测剖面',dict(dimensions=[dict(label='重量',min=0,max=100,unit='g'),dict(label='耗时',min=0,max=60,unit='min'),dict(label='误差',min=0,max=10,unit='%'),dict(label='成本',min=0,max=200,unit='元')],records=[dict(label='A',values=[35,25,3,90]),dict(label='B',values=[60,20,5,120]),dict(label='C',values=[45,41,2,65])]),'各轴位置按声明范围映射，悬停查看原量纲。')
add(g,'region_map','区域分布地图','将同口径指标映射到用户提供的区域边界','必须有可靠地理边界和分母；不能当成距离/导航地图','native','区域分布图形示意',dict(regions=[dict(label='示例区A',polygon=[[0,0],[2,0],[2,1.5],[0,1.5]],value=24),dict(label='示例区B',polygon=[[2,0],[4,0],[4,1.5],[2,1.5]],value=50),dict(label='示例区C',polygon=[[0,1.5],[2,1.5],[2,3],[0,3]],value=12),dict(label='示例区D',polygon=[[2,1.5],[4,1.5],[4,3],[2,3]],value=None)],unit='条',geometry_basis='合成平面区域，仅演示区域边界填色；非实际地图。'),'真实业务须提供已核验边界坐标、投影与指标；未知为灰色。',True)
g=groups[5]
add(g,'network','关系网络图','真实共同出现、接口、引用或知识关联','网络关联不表示因果；坐标布局不是地理位置','native','研究对象之间的非因果关系',dict(nodes=[dict(id='a',label='模块A',x=.5,y=.42),dict(id='b',label='模块B',x=.13,y=.12),dict(id='c',label='模块C',x=.85,y=.16),dict(id='d',label='模块D',x=.22,y=.85),dict(id='e',label='模块E',x=.78,y=.81)],edges=[{'from':'a','to':'b','label':'共享接口'},{'from':'a','to':'c','label':'共有测量'},{'from':'a','to':'d','label':'引用'},{'from':'c','to':'e','label':'共有测量'},{'from':'d','to':'e','label':'同一批次'}]),'合成无向关系；实际接口须有来源。',True)
from PIL import Image,ImageDraw
from io import BytesIO
import base64
def graphic(variant):
 im=Image.new('RGB',(700,390),'#f1f4ef');d=ImageDraw.Draw(im);d.rounded_rectangle((135,100,565,290),radius=24,fill='#c6d8d1',outline='#577d74',width=4);d.rounded_rectangle((180,140,525,250),radius=10,fill='#fdfcf8',outline='#8ea9b1',width=3);d.rectangle((335,141,365,249),fill='#a9c1b7');d.ellipse((230 if variant==1 else 260,171,280 if variant==1 else 310,221),fill='#00645f');d.rectangle((410,174,480,218),fill='#b98b50');bio=BytesIO();im.save(bio,format='PNG');return 'data:image/png;base64,'+base64.b64encode(bio.getvalue()).decode()
a1=graphic(1);a2=graphic(2)
g=groups[6]
add(g,'image_compare','原图／案例图并列','产品图片、实验前后照片、结构界面并列','保留原始照片、视角与尺度；不同样本不得冒充前后对照','native','两张结构示意图的并列比较',dict(items=[dict(label='示意A',src=a1,alt='合成结构示意A',detail='左侧圆形标记位置A。'),dict(label='示意B',src=a2,alt='合成结构示意B',detail='左侧圆形标记位置B。')]),'两张是程序构造的示意图，不是实际产品照片。',True)
add(g,'annotated_image','图片证据定位图','原图上标注证据点、观察位置及编号','坐标仅为原图百分比定位；不改原图、不制造缺陷','native','结构示意图上的观察点',dict(image=dict(src=a1,alt='合成结构图'),markers=[dict(x=36.4,y=50.3,label='观察点1：示意圆形区'),dict(x=50,y=48,label='观察点2：示意界面'),dict(x=63.6,y=50.2,label='观察点3：示意矩形区')]),'原图为合成示意，编号为相对位置。',True)

# Persist full registry and gallery. Status is explicitly synthetic.
save(BASE/'references/component_registry.json',registry)
save(P/'gallery.json',dict(title='专家群洞察可视化组件库',subtitle='60类研究表达 · 交互式统计图、复杂关系图、研究证据与战略规划组件 · 可搜索、可折叠、可离线打开',gallery=True,sources={},groups=groups))
print('components',len(registry),'interactive',sum(x['implementation']=='plotly' for x in registry))
