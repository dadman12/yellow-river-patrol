// 《宁夏黄河保护条例》节选（演示稿）——与 backend/data/regulation_source.jsonl 保持一致
// 用于法规库页面浏览，不参与后端检索

export interface RegulationEntry {
  clause_no: string
  law_name: string
  chapter: string
  text: string
  categories: string[]
  keywords: string[]
}

export const REGULATIONS: RegulationEntry[] = [
  {
    clause_no: '第六条',
    law_name: '宁夏黄河保护条例（节选·演示稿）',
    chapter: '第二章 规划与管控',
    text: '黄河干流宁夏段岸线范围内的新建、改建、扩建项目，应当符合岸线保护与利用规划，不得侵占河道管理范围。',
    categories: ['河道违建'],
    keywords: ['岸线', '规划', '侵占河道'],
  },
  {
    clause_no: '第十条',
    law_name: '宁夏黄河保护条例（节选·演示稿）',
    chapter: '第三章 水污染防治',
    text: '禁止向黄河干流及支流排放未经处理或者超过排放标准的污水。任何单位和个人不得设置非法排污口。',
    categories: ['排污口'],
    keywords: ['排污口', '污水', '直排', '排放标准'],
  },
  {
    clause_no: '第十一条',
    law_name: '宁夏黄河保护条例（节选·演示稿）',
    chapter: '第三章 水污染防治',
    text: '县级人民政府应当组织排查入河排污口，建立排污口台账，对非法设置的排污口依法予以封堵或者整治。',
    categories: ['排污口'],
    keywords: ['入河排污口', '排查', '封堵', '台账'],
  },
  {
    clause_no: '第十二条',
    law_name: '宁夏黄河保护条例（节选·演示稿）',
    chapter: '第三章 水污染防治',
    text: '发现入河排污口异常排放的，应当及时报告生态环境主管部门，并采取必要的应急处置措施。',
    categories: ['排污口'],
    keywords: ['异常排放', '报告', '应急处置'],
  },
  {
    clause_no: '第十五条',
    law_name: '宁夏黄河保护条例（节选·演示稿）',
    chapter: '第四章 河道与岸线保护',
    text: '禁止在黄河河道管理范围内倾倒、堆放、丢弃生活垃圾、建筑垃圾以及其他废弃物。',
    categories: ['河道漂浮垃圾', '岸边违规堆物'],
    keywords: ['倾倒', '堆放', '生活垃圾', '建筑垃圾', '废弃物'],
  },
  {
    clause_no: '第十六条',
    law_name: '宁夏黄河保护条例（节选·演示稿）',
    chapter: '第四章 河道与岸线保护',
    text: '县级人民政府应当组织有关部门和乡镇人民政府开展河道保洁，及时清理河道内漂浮物和岸线堆积物。',
    categories: ['河道漂浮垃圾'],
    keywords: ['河道保洁', '漂浮物', '清理', '岸线堆积物'],
  },
  {
    clause_no: '第十七条',
    law_name: '宁夏黄河保护条例（节选·演示稿）',
    chapter: '第四章 河道与岸线保护',
    text: '从事河道采砂、岸线整治等活动的单位和个人，不得破坏堤岸、护坡等防洪工程设施。',
    categories: ['堤岸破损'],
    keywords: ['堤岸', '护坡', '防洪工程', '破坏'],
  },
  {
    clause_no: '第十八条',
    law_name: '宁夏黄河保护条例（节选·演示稿）',
    chapter: '第四章 河道与岸线保护',
    text: '发现堤岸、护坡出现裂缝、塌陷、破损等险情的，应当立即设置警示标志并报告水行政主管部门。',
    categories: ['堤岸破损'],
    keywords: ['裂缝', '塌陷', '破损', '警示标志', '水行政主管部门'],
  },
  {
    clause_no: '第十九条',
    law_name: '宁夏黄河保护条例（节选·演示稿）',
    chapter: '第四章 河道与岸线保护',
    text: '未经批准不得在黄河河道管理范围内堆放物料、搭建临时设施或者从事影响河势稳定的活动。',
    categories: ['岸边违规堆物'],
    keywords: ['堆放物料', '临时设施', '河势稳定', '未经批准'],
  },
  {
    clause_no: '第二十条',
    law_name: '宁夏黄河保护条例（节选·演示稿）',
    chapter: '第四章 河道与岸线保护',
    text: '乡镇人民政府、街道办事处应当组织生态管护人员开展日常巡查，发现违法行为及时劝阻并报告有关部门。',
    categories: ['岸边违规堆物', '河道漂浮垃圾'],
    keywords: ['日常巡查', '劝阻', '报告', '生态管护'],
  },
  {
    clause_no: '第二十三条',
    law_name: '宁夏黄河保护条例（节选·演示稿）',
    chapter: '第五章 生态保护与修复',
    text: '县级以上人民政府应当加强黄河岸线生态修复，对破损岸坡采取护岸、绿化等措施恢复生态功能。',
    categories: ['堤岸破损'],
    keywords: ['生态修复', '破损岸坡', '护岸', '绿化'],
  },
  {
    clause_no: '第二十六条',
    law_name: '宁夏黄河保护条例（节选·演示稿）',
    chapter: '第六章 监督管理',
    text: '建立黄河保护网格化监管机制，网格员发现河道漂浮垃圾、岸线堆物、堤岸破损等问题，应当通过巡护记录及时上报。',
    categories: ['河道漂浮垃圾', '岸边违规堆物', '堤岸破损'],
    keywords: ['网格化', '网格员', '巡护记录', '上报'],
  },
  {
    clause_no: '第二十八条',
    law_name: '宁夏黄河保护条例（节选·演示稿）',
    chapter: '第六章 监督管理',
    text: '对巡护发现的问题实行清单管理，明确责任单位、整改措施和完成时限，并跟踪复查。',
    categories: ['河道漂浮垃圾', '岸边违规堆物', '堤岸破损', '排污口'],
    keywords: ['清单管理', '责任单位', '整改措施', '完成时限', '复查'],
  },
  {
    clause_no: '第三十条',
    law_name: '宁夏黄河保护条例（节选·演示稿）',
    chapter: '第七章 法律责任',
    text: '违反本条例规定，向黄河水体排放未经处理污水的，由生态环境主管部门责令改正，并依法予以处罚。',
    categories: ['排污口'],
    keywords: ['责令改正', '处罚', '生态环境主管部门'],
  },
]

export const REGULATION_CATEGORIES = Array.from(
  new Set(REGULATIONS.flatMap((item) => item.categories)),
)