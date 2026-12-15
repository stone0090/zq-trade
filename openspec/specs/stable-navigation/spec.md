# stable-navigation Specification

## Purpose

稳定站点独立提供原有扫描和复核入口，保留用户收藏的首页地址，避免退役实验入口和新项目混淆，保护已有标注记录。

## Requirements

### Requirement: 稳定站点独立运行

站点 SHALL 保留原业务导航，移除版本切换栏和旧实验访问入口，历史标注继续保留。

#### Scenario: 访问稳定页

- **WHEN** 分别打开 /、/v1 和 /annotations/evaluation
- **THEN** 均成功显示既有业务页和服务状态，导航无版本切换栏

#### Scenario: 旧链接失效

- **WHEN** 请求 /v2、/compare、/api/gt/compare/ai 或旧工作台 JS 和 CSS
- **THEN** 均返回 404，不触发计算或跳转

#### Scenario: 原始证据不变

- **WHEN** 从封板版升级并打开稳定页
- **THEN** 原 AI 标注、人工复核、系统评级与试标记录保持不变
