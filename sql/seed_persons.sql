-- ============================================================
-- 红军长征足迹数字展系统 人物专题种子脚本
-- 内容：10 位长征核心人物（person + 中英 person_lang + person_battle_rel 关联）
-- 依据：公开权威党史史料口径
-- 幂等：可重复执行（先清空关联/多语言/主表再插入）
-- ============================================================

USE long_march;

DELETE FROM long_march_person_battle_rel;
DELETE FROM long_march_person_lang;
DELETE FROM long_march_person;

-- ------------------------------------------------------------
-- 1. 人物主表
-- ------------------------------------------------------------
INSERT INTO long_march_person (id, avatar_url, birth_date, native_place, duty, troop, enable) VALUES
(1, NULL, '1893-1976', '湖南湘潭', '中共中央政治局常委、前敌总指挥', '红一方面军', 1),
(2, NULL, '1898-1976', '江苏淮安', '红军总政委', '红一方面军', 1),
(3, NULL, '1886-1976', '四川仪陇', '红军总司令', '红一方面军', 1),
(4, NULL, '1898-1974', '湖南湘潭', '红三军团军团长', '红三军团', 1),
(5, NULL, '1892-1986', '四川开县（今重庆开州）', '红军总参谋长、先遣队司令', '红军总司令部', 1),
(6, NULL, '1899-1992', '重庆江津', '红一军团政治委员', '红一军团', 1),
(7, NULL, '1897-1986', '广东梅县', '红军前敌总指挥部参谋长', '军委纵队', 1),
(8, NULL, '1900-1976', '江苏南汇（今上海）', '中共中央总书记（遵义会议后负总责）', '军委纵队', 1),
(9, NULL, '1906-1974', '安徽泾县', '红军总政治部主任', '军委纵队', 1),
(10, NULL, '1907-1971', '湖北黄冈', '红一军团军团长', '红一军团', 1);

-- ------------------------------------------------------------
-- 2. 人物多语言文本（zh-CN）
-- ------------------------------------------------------------
INSERT INTO long_march_person_lang (person_id, lang_code, person_name, life_brief, march_story, history_evaluation) VALUES
(1, 'zh-CN', '毛泽东',
 '1893 年 12 月生于湖南湘潭韶山。伟大的马克思主义者，中国共产党、中国人民解放军和中华人民共和国的主要缔造者和领导人。',
 '长征初期遭受排挤。遵义会议上确立了在党中央和红军的领导地位。此后指挥中央红军四渡赤水、巧渡金沙江、强渡大渡河、突破腊子口，摆脱数十万敌军围追堵截，到达陕北。写下《忆秦娥·娄山关》《七律·长征》等豪迈诗篇。',
 '长征确立了毛泽东在红军和党中央的领导地位。他的军事指挥艺术，是长征以少胜多、转危为安的根本保证。'),
(2, 'zh-CN', '周恩来',
 '1898 年 3 月生于江苏淮安。伟大的马克思主义者，杰出的无产阶级革命家、政治家、军事家。',
 '长征中任红军总政委，协助毛泽东指挥全军。遵义会议上支持毛泽东的正确主张，是三人军事指挥小组成员，负责长征途中的具体军事指挥与组织协调。',
 '周恩来以卓越的组织协调能力，为遵义会议成功和长征胜利作出了重要贡献。'),
(3, 'zh-CN', '朱德',
 '1886 年 12 月生于四川仪陇。伟大的无产阶级革命家、军事家，中国人民解放军的主要缔造者之一。',
 '长征中任红军总司令。与毛泽东共同指挥全军，率红一方面军爬雪山、过草地，历经湘江战役、四渡赤水、飞夺泸定桥等重大战斗，始终在前线指挥。',
 '朱德作为红军总司令，以坚定的革命意志和卓越的指挥，成为全军团结的旗帜。'),
(4, 'zh-CN', '彭德怀',
 '1898 年 10 月生于湖南湘潭。无产阶级革命家、军事家，党和军队的杰出领导人。',
 '长征中任红三军团军团长，率部担任湘江战役、强渡乌江、娄山关战斗的主攻任务。遵义战役中率部再克娄山关、重占遵义，立下战功。',
 '彭德怀作战勇猛、敢打硬仗，红三军团在长征中屡当先锋，为长征胜利作出重要贡献。'),
(5, 'zh-CN', '刘伯承',
 '1892 年 12 月生于四川开县。无产阶级革命家、军事家，马克思主义军事理论家。',
 '长征中任红军总参谋长，后兼任先遣队司令。率部巧渡金沙江、强渡大渡河、飞夺泸定桥，为红军打开北上通道。',
 '刘伯承以高超的军事谋略和指挥，为红军渡过金沙江、大渡河天险作出关键贡献。'),
(6, 'zh-CN', '聂荣臻',
 '1899 年 12 月生于重庆江津。无产阶级革命家、军事家。',
 '长征中任红一军团政治委员，与林彪率红一军团参加湘江战役、娄山关战斗、飞夺泸定桥等关键战斗。',
 '聂荣臻善于政治工作和战场指挥，为红一军团在长征中屡建战功发挥了重要作用。'),
(7, 'zh-CN', '叶剑英',
 '1897 年 4 月生于广东梅县。无产阶级革命家、军事家。',
 '长征中任红军前敌总指挥部参谋长。在红军过草地期间，及时向中央报告重要情况，为党和红军的团结作出特殊贡献。',
 '叶剑英在长征关键时刻以清醒的政治头脑和敏锐判断，保卫了党中央的安全。'),
(8, 'zh-CN', '张闻天',
 '1900 年 8 月生于江苏南汇。无产阶级革命家、理论家。',
 '遵义会议上作反对错误军事路线的报告，支持毛泽东的正确主张。会后在党中央负总责，为确立和维护新的中央领导作出贡献。',
 '张闻天以共产党人的坦荡胸怀，在遵义会议转折中发挥了重要作用。'),
(9, 'zh-CN', '王稼祥',
 '1906 年 8 月生于安徽泾县。无产阶级革命家。',
 '遵义会议上坚定支持毛泽东的正确主张，是促成会议转折的关键人物之一。会后与毛泽东、周恩来组成三人军事指挥小组。',
 '王稼祥在遵义会议的关键时刻投下关键一票，对确立毛泽东领导地位起了重要作用。'),
(10, 'zh-CN', '林彪',
 '1907 年 12 月生于湖北黄冈。军事家。',
 '长征中任红一军团军团长，率部参加湘江战役、娄山关战斗、飞夺泸定桥等关键战斗，担任长征先锋。',
 '林彪指挥的红一军团在长征中屡当先锋，以灵活机动的战术完成多项攻坚任务。');

-- ------------------------------------------------------------
-- 3. 人物多语言文本（en-US）
-- ------------------------------------------------------------
INSERT INTO long_march_person_lang (person_id, lang_code, person_name, life_brief, march_story, history_evaluation) VALUES
(1, 'en-US', 'Mao Zedong',
 'Born December 1893 in Shaoshan, Xiangtan, Hunan. Great Marxist, principal founder of the CPC, the PLA and the PRC.',
 'Marginalized early in the Long March, he established leadership at the Zunyi Conference, then directed the four Chishui crossings, the Jinsha crossing, the Dadu River and the breakthrough at Lazikou. He wrote poems including "Remembering Qin\'e: Loushanguan" and "The Long March".',
 'The Long March established Mao\'s leadership; his military command was fundamental to victory against overwhelming odds.'),
(2, 'en-US', 'Zhou Enlai',
 'Born March 1898 in Huai\'an, Jiangsu. Great proletarian revolutionary, statesman and military leader.',
 'Served as the Red Army\'s Political Commissar, supported Mao at the Zunyi Conference, and was a member of the three-man military command group, handling operational coordination throughout the march.',
 'Zhou\'s organizational skill was vital to the Zunyi Conference and the Long March victory.'),
(3, 'en-US', 'Zhu De',
 'Born December 1886 in Yilong, Sichuan. Great proletarian revolutionary and military strategist, principal founder of the PLA.',
 'Served as Commander-in-Chief of the Red Army, commanding alongside Mao through the Xiang River, Chishui, Luding Bridge and snow-mountain-grassland marches.',
 'As Commander-in-Chief, Zhu De was the banner of unity for the entire army.'),
(4, 'en-US', 'Peng Dehuai',
 'Born October 1898 in Xiangtan, Hunan. Proletarian revolutionary and military leader.',
 'Commanded the 3rd Army Corps in the vanguard at the Xiang River, the Wujiang crossing and Loushanguan, winning distinction in the Zunyi campaign.',
 'Peng\'s corps repeatedly led the assaults, making key contributions to the march.'),
(5, 'en-US', 'Liu Bocheng',
 'Born December 1892 in Kai County, Sichuan. Proletarian revolutionary and military strategist.',
 'Served as Chief of Staff of the Red Army and commander of the vanguard force, directing the Jinsha crossing and the Dadu River / Luding Bridge operations.',
 'Liu\'s strategy was decisive in crossing the Jinsha and Dadu natural barriers.'),
(6, 'en-US', 'Nie Rongzhen',
 'Born December 1899 in Jiangjin, Chongqing. Proletarian revolutionary and military leader.',
 'Political Commissar of the 1st Army Corps, fighting alongside Lin Biao at the Xiang River, Loushanguan and Luding Bridge.',
 'Nie combined political work and command, contributing to the 1st Corps\' battlefield achievements.'),
(7, 'en-US', 'Ye Jianying',
 'Born April 1897 in Meixian, Guangdong. Proletarian revolutionary and military leader.',
 'Chief of Staff of the Red Army\'s vanguard headquarters. During the grasslands march he promptly reported critical developments to the Central Committee.',
 'Ye\'s clear political judgment at critical moments safeguarded the Party Central Committee.'),
(8, 'en-US', 'Zhang Wentian',
 'Born August 1900 in Nanhui, Jiangsu. Proletarian revolutionary and theorist.',
 'At the Zunyi Conference he spoke out against the erroneous military line and supported Mao; afterwards he led the Party Central Committee.',
 'With principled frankness, Zhang played an important role in the Zunyi turning point.'),
(9, 'en-US', 'Wang Jiaxiang',
 'Born August 1906 in Jingxian, Anhui. Proletarian revolutionary.',
 'Firmly supported Mao at the Zunyi Conference, and joined the three-man military command group afterwards.',
 'Wang cast the decisive vote that helped establish Mao\'s leadership.'),
(10, 'en-US', 'Lin Biao',
 'Born December 1907 in Huanggang, Hubei. Military commander.',
 'Commanded the 1st Army Corps as vanguard at the Xiang River, Loushanguan and Luding Bridge.',
 'Lin\'s 1st Corps repeatedly led the advance with flexible tactics.');

-- ------------------------------------------------------------
-- 4. 人物-战斗关联（battle_id: 2湘江 3乌江 4四渡赤水 5娄山关 6金沙江 7泸定桥 8腊子口）
-- ------------------------------------------------------------
INSERT INTO long_march_person_battle_rel (person_id, battle_id) VALUES
(1,2),(1,3),(1,4),(1,5),(1,6),(1,7),(1,8),
(2,2),(2,3),(2,4),(2,5),(2,6),(2,7),(2,8),
(3,2),(3,3),(3,4),(3,5),(3,6),(3,7),(3,8),
(4,2),(4,3),(4,5),
(5,6),(5,7),
(6,2),(6,5),(6,7),
(7,2),(7,4),
(8,4),(8,5),
(9,4),(9,5),
(10,2),(10,5),(10,7);

-- ============================================================
-- 人物专题完成：10 位人物 + 20 条中英多语言 + 35 条战斗关联。
-- ============================================================
