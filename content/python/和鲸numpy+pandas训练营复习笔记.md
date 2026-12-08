1. df取数策略
![[Pasted image 20260701213032.png]]
 2. df函数取数规则
![[Pasted image 20260701213456.png]]
![[Pasted image 20260701213512.png]]
 3. data['代码'].isnull().values 这里的values是将serise转为np数组
 4. dorpna函数规则
![[Pasted image 20260701214534.png]]

5. 数据训练标准流程
完整流程：

数据清洗 → 特征工程 → 填补缺失值 → 训练主模型(预测Survived) → 评估 → 调优 → 提交
                        ↑
                  你现在在这里
              （用随机森林当"填数工具"）






