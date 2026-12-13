# 七例 GT 冻结评级影子对照

发布版本 `ac2ef26f108eb9c713be74f058804d7782c63e769ea14b366f9401e4fcfbbbdf`。同卡只读测算，仅计交易所日程，未核验个股停复牌。
缺证列列出五个结构字段中无精确值的项，含分支可选项。LK/SF 不适用也不能通过共同门槛。所有结果均无交易及通知资格。

|代码|截止|DL/PT/LK/SF|future_14d_hours|v4|v5|缺证|已确认否决|行情摘要前12位|
|---|---|---|---|---|---|---|---|---|
|603233|2026-03-09 15:00:00|C/不适用/不适用/不适用|40|other|other|n, clean_pt_rounds, structure_broken, waiting_third, excessive_release|—|5eb4cd0f68f2|
|300346|2026-11-20 15:00:00|C/不适用/不适用/不适用|40|other|other|n, clean_pt_rounds, structure_broken, waiting_third, excessive_release|—|4d7654d3a0e2|
|TBCH|2026-10-02 11:30:00|S/A/A/2nd|70|week|week|n, clean_pt_rounds, structure_broken, waiting_third, excessive_release|—|8f07756c2d9c|
|FOXA|2026-03-04 10:30:00|C/不适用/不适用/不适用|70|other|other|n, clean_pt_rounds, structure_broken, waiting_third, excessive_release|—|f2e6ce734c26|
|FLEX|2026-09-24 16:00:00|S/C/B/不适用|70|other|other|n, clean_pt_rounds, structure_broken, excessive_release|rating.platform_short_window 最多 1 轮，排除等待第三轮|aea54ed5d0e7|
|002459|2026-11-05 11:30:00|S/C/A/不适用|40|other|other|n, clean_pt_rounds, structure_broken, waiting_third, excessive_release|—|f35e92717f1a|
|TGLS|2026-11-02 16:00:00|S/A/A/2nd|70|week|week|n, clean_pt_rounds, structure_broken, waiting_third, excessive_release|—|c40915593008|

## 合成对照（非 GT）

CN 截止 2026-12-13，次日全天停牌，其余正常。均为两轮、LK=B、SF=1st、无过度释放。成熟组明确等待第三轮，仅切换破位标志。

|夹具|DL/PT|n + future_14d_hours|破位|v5|
|---|---|---|---|---|
|发育正例|C/C|54+36=90|None|fortnight|
|发育反例|C/C|53+36=89|None|other|
|成熟正例|S/C|100+36=136|False|fortnight|
|成熟反例|S/C|100+36=136|True|other|
