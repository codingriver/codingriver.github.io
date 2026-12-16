# 功能决定

工作空间 / 功能 / 版本 / 负责人  
问题编号、原题、选项、推荐、原答  
现行决定、替代关系、复核证据、未决项  
行为差异、验收输入和期望、需同步的记录

```json
{"id":"A1","workspace":"demo","feature":"slot","state":"confirmed","value":20,"source":"Q1","check":"18+5=20"}
{"id":"A2","workspace":"demo","feature":"slot","state":"proposed","value":30,"source":"Q2"}
{"id":"A3","workspace":"demo","feature":"slot","state":"confirmed","value":30,"source":"Q2/review","check":"20+5=25","replaces":"A1","adopts":"A2"}
```
