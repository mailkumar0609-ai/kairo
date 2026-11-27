# Sparse-data experiment (4 h vitals, basic labs at p=0.5)

Thresholds set on validation for 0.5 alarms/patient-day.

| test set      | setting                           |   AUROC |   warned |   alarms/pt-day |
|:--------------|:----------------------------------|--------:|---------:|----------------:|
| internal_test | full data, full model             |   0.812 |    0.600 |           0.515 |
| internal_test | sparse (4 h), full model          |   0.616 |    0.185 |           0.188 |
| internal_test | sparse (4 h), sparse-native model |   0.789 |    0.566 |           0.516 |
| external_test | full data, full model             |   0.760 |    0.386 |           0.285 |
| external_test | sparse (4 h), full model          |   0.584 |    0.087 |           0.082 |
| external_test | sparse (4 h), sparse-native model |   0.755 |    0.422 |           0.335 |
