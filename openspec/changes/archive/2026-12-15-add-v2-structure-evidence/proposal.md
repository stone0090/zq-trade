# Proposal

## Why

M2-D 需要在 B 的双图上复核同一小时、同一方向看的是哪条候选带，区分接触、独立返回与穿越后的恢复。仅靠等级无法定位差异。

## What Changes

新增固定入口的纯函数，按显式父窗与候选带独立回放，输出可追到冻结 K 的证据和缺证原因。以合成小时序列验收。

## Capabilities

### New Capabilities

- `v2-structure-evidence` 提供有版本的 V2 结构与 PT 证据回执。

### Modified Capabilities

无。

## Impact

仅新增 core/rating_v2、独立测试与本变更文档。V1、评级、GT、服务和调度保持原状，B 在集成时接线。
