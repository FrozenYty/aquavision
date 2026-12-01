-- =============================================================================
-- aquavision 数据库脚本 v1.0.0（MySQL 8.0+ / InnoDB / utf8mb4）
-- 生成日期：2026-11-18
-- 事实来源：server/app/models.py（经 SQLAlchemy 提取为 schema.json 后生成）
-- 生成器：build/db/generate_sql.py，请修改生成器而不是直接编辑本文件
--
-- 说明：
--   1. 本脚本建立 14 张表、25 个命名索引、2 个表级命名唯一约束，并写入 species_dict 的 4 行种子数据；
--   2. 管理员账号（admin）与 model_version 记录由 scripts/init_db.py 创建，本脚本不写入；
--   3. 16 个外键均未声明级联删除/更新规则（代码里是裸 ForeignKey），删除顺序由应用层
--      （routers/demo.py）手工控制；
--   4. 非空标记取自 schema.json 的 nullable=false：docs/data-model-en.md 漏标了 40 处，以代码为准；
--   5. 10 个列级 UNIQUE 写在列定义内；2 个表级命名唯一约束在所有表建完之后用 ALTER 追加；
--   6. 时间列按代码约定存 naive UTC；MySQL TIMESTAMP 会按会话时区解释写入值，部署时统一 session time_zone；
--   7. MySQL 8.0 默认 explicit_defaults_for_timestamp=ON；若服务器关闭该选项，TIMESTAMP 列会被隐式
--      赋予自动默认值，部署时请保持开启；
--   8. 执行方式：mysql -u <user> -p < database-script-v1.0.sql
-- =============================================================================

SET NAMES utf8mb4;

-- ----------------------------------------------------------------------------
-- 表 1/14：sys_user 用户表
-- ----------------------------------------------------------------------------
CREATE TABLE `sys_user` (
  `user_id` BIGINT NOT NULL AUTO_INCREMENT COMMENT '用户主键',
  `username` VARCHAR(64) NOT NULL UNIQUE COMMENT '登录名',
  `phone` VARCHAR(20) UNIQUE COMMENT '手机号，展示时脱敏',
  `email` VARCHAR(128) UNIQUE COMMENT '邮箱，与手机号至少填一项',
  `password_hash` VARCHAR(128) NOT NULL COMMENT '加盐哈希后的密码',
  `salt` VARCHAR(32) NOT NULL COMMENT '密码盐值',
  `role_code` VARCHAR(16) NOT NULL COMMENT '角色码（observer 采集员／analyst 分析员／algo 算法／admin 管理员）',
  `real_name` VARCHAR(64) NOT NULL COMMENT '真实姓名',
  `status` SMALLINT NOT NULL DEFAULT 1 COMMENT '账号状态：1 启用／0 停用',
  `fail_count` SMALLINT NOT NULL DEFAULT 0 COMMENT '连续登录失败次数',
  `locked_until` TIMESTAMP COMMENT '锁定截止时间',
  `last_login_at` TIMESTAMP COMMENT '最近登录时间',
  `token_epoch` INT NOT NULL DEFAULT 0 COMMENT '令牌纪元：改密码时自增，令牌携带签发时的值，旧值一律拒绝（NFR-S-05）',
  `created_at` TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
  PRIMARY KEY (`user_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci COMMENT='用户表：账号、角色与登录状态';

-- ----------------------------------------------------------------------------
-- 表 2/14：species_dict 物种字典表
-- ----------------------------------------------------------------------------
CREATE TABLE `species_dict` (
  `species_id` BIGINT NOT NULL AUTO_INCREMENT COMMENT '物种主键',
  `class_code` VARCHAR(32) NOT NULL UNIQUE COMMENT '类别码，必须与模型 labels.txt 完全一致且顺序相同',
  `cn_name` VARCHAR(32) NOT NULL COMMENT '中文展示名',
  `latin_name` VARCHAR(64) COMMENT '拉丁名',
  `category` SMALLINT NOT NULL COMMENT '类别：1 经济种／2 敌害种／3 环境物',
  `conf_thr` NUMERIC(4,2) NOT NULL DEFAULT 0.50 COMMENT '分类别置信度阈值',
  `in_stat` SMALLINT NOT NULL DEFAULT 1 COMMENT '是否计入统计：1 计入／0 不计入',
  `status` SMALLINT NOT NULL DEFAULT 1 COMMENT '字典状态：1 启用／0 停用',
  `remark` VARCHAR(255) COMMENT '形态与危害说明',
  `created_at` TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
  PRIMARY KEY (`species_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci COMMENT='物种字典表：类别定义与分类别阈值';

-- ----------------------------------------------------------------------------
-- 表 3/14：model_version 模型版本表
-- ----------------------------------------------------------------------------
CREATE TABLE `model_version` (
  `model_id` BIGINT NOT NULL AUTO_INCREMENT COMMENT '模型版本主键',
  `version_name` VARCHAR(64) NOT NULL UNIQUE COMMENT '版本名，如 v8n-E3-001',
  `weight_path` VARCHAR(512) NOT NULL COMMENT 'pt 权重路径',
  `onnx_path` VARCHAR(512) COMMENT 'ONNX 路径',
  `labels_path` VARCHAR(512) NOT NULL COMMENT '类别顺序文件路径',
  `dataset_ref` VARCHAR(128) COMMENT '数据集快照编号',
  `map50` NUMERIC(5,4) COMMENT 'mAP@0.5',
  `map50_95` NUMERIC(5,4) COMMENT 'mAP@0.5:0.95',
  `recall_avg` NUMERIC(5,4) COMMENT '平均召回率',
  `fps` NUMERIC(6,2) COMMENT '推理帧率',
  `params_m` NUMERIC(6,2) COMMENT '参数量（百万）',
  `status` SMALLINT NOT NULL DEFAULT 0 COMMENT '版本状态：0 候选／1 线上／2 已下线',
  `is_online` SMALLINT NOT NULL DEFAULT 0 COMMENT '是否当前线上版本：1 是／0 否',
  `created_at` TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '登记时间',
  PRIMARY KEY (`model_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci COMMENT='模型版本表：权重、指标与上线状态';

-- ----------------------------------------------------------------------------
-- 表 4/14：sys_param 系统参数表
-- ----------------------------------------------------------------------------
CREATE TABLE `sys_param` (
  `param_id` BIGINT NOT NULL AUTO_INCREMENT COMMENT '参数主键',
  `param_key` VARCHAR(64) NOT NULL UNIQUE COMMENT '参数键，如 retention_days、max_concurrency',
  `param_value` VARCHAR(255) NOT NULL COMMENT '参数值，以文本存储',
  `value_type` VARCHAR(16) NOT NULL COMMENT '值类型：int／float／bool／str，用于还原参数类型',
  `remark` VARCHAR(255) COMMENT '参数用途',
  `updated_by` BIGINT COMMENT '最后修改人',
  `updated_at` TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '修改时间',
  PRIMARY KEY (`param_id`),
  CONSTRAINT `fk_sys_param_updated_by` FOREIGN KEY (`updated_by`) REFERENCES `sys_user` (`user_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci COMMENT='系统参数表：运行参数，键值形式，带审计';

-- ----------------------------------------------------------------------------
-- 表 5/14：media_asset 图像资源表
-- ----------------------------------------------------------------------------
CREATE TABLE `media_asset` (
  `asset_id` BIGINT NOT NULL AUTO_INCREMENT COMMENT '影像资源主键',
  `frame_id` VARCHAR(32) NOT NULL UNIQUE COMMENT '帧号，格式 YYYYMMDDTHHMMSS-mmmm',
  `session_id` VARCHAR(32) NOT NULL COMMENT '采集会话号，一次连续采集为同一值',
  `point_code` VARCHAR(32) NOT NULL COMMENT '监测点位',
  `file_path` VARCHAR(512) NOT NULL COMMENT '相对 data/ 的原始帧路径',
  `thumb_path` VARCHAR(512) COMMENT '缩略图路径',
  `file_size` BIGINT NOT NULL COMMENT '文件字节数',
  `file_hash` CHAR(64) NOT NULL COMMENT 'SHA-256 内容哈希，用于入库去重',
  `captured_at` TIMESTAMP NOT NULL COMMENT '采集时间（UTC，毫秒精度）',
  `width` INT NOT NULL COMMENT '像素宽',
  `height` INT NOT NULL COMMENT '像素高',
  `exposure_us` INT COMMENT '曝光时间（微秒），用于复现',
  `gain_db` NUMERIC(5,2) COMMENT '增益（dB），用于复现',
  `quality_score` SMALLINT NOT NULL DEFAULT 0 COMMENT '质量总分 0–100',
  `quality_flag` SMALLINT NOT NULL DEFAULT 0 COMMENT '质量标记：0 合格／1 需重拍',
  `is_retake` SMALLINT NOT NULL DEFAULT 0 COMMENT '是否为重拍帧：1 是／0 否',
  `created_at` TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '入库时间',
  PRIMARY KEY (`asset_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci COMMENT='图像资源表：一帧影像及其元数据';

-- ----------------------------------------------------------------------------
-- 表 6/14：detect_task 检测任务表
-- ----------------------------------------------------------------------------
CREATE TABLE `detect_task` (
  `task_id` BIGINT NOT NULL AUTO_INCREMENT COMMENT '任务主键',
  `task_code` VARCHAR(32) NOT NULL UNIQUE COMMENT '任务编号，规则 DTyyMMdd-序号',
  `task_type` SMALLINT NOT NULL COMMENT '任务类型：1 即时／2 批量',
  `model_version_id` BIGINT COMMENT '所用模型版本',
  `asset_count` INT NOT NULL COMMENT '任务帧数',
  `conf_thr` NUMERIC(4,2) NOT NULL DEFAULT 0.50 COMMENT '置信度阈值',
  `iou_thr` NUMERIC(4,2) NOT NULL DEFAULT 0.45 COMMENT 'IoU 阈值',
  `max_det` INT NOT NULL DEFAULT 100 COMMENT '单图最大检测数',
  `class_filter` VARCHAR(256) COMMENT '参与检测的类别码（JSON 数组），空为全部',
  `status` SMALLINT NOT NULL DEFAULT 0 COMMENT '任务状态：0 排队／1 运行／2 完成／3 失败／4 取消',
  `progress` SMALLINT NOT NULL DEFAULT 0 COMMENT '进度百分比',
  `obj_count` INT NOT NULL DEFAULT 0 COMMENT '目标总数',
  `error_msg` VARCHAR(512) COMMENT '失败原因',
  `created_by` BIGINT COMMENT '创建人',
  `created_at` TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
  `finished_at` TIMESTAMP COMMENT '完成时间',
  PRIMARY KEY (`task_id`),
  CONSTRAINT `fk_detect_task_model_version_id` FOREIGN KEY (`model_version_id`) REFERENCES `model_version` (`model_id`),
  CONSTRAINT `fk_detect_task_created_by` FOREIGN KEY (`created_by`) REFERENCES `sys_user` (`user_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci COMMENT='检测任务表：一次识别的模型、参数与进度';

-- ----------------------------------------------------------------------------
-- 表 7/14：detect_task_item 任务工作项表
-- ----------------------------------------------------------------------------
CREATE TABLE `detect_task_item` (
  `item_id` BIGINT NOT NULL AUTO_INCREMENT COMMENT '工作项主键',
  `task_id` BIGINT NOT NULL COMMENT '所属任务',
  `asset_id` BIGINT NOT NULL COMMENT '分配给该任务的一帧',
  `state` SMALLINT NOT NULL DEFAULT 0 COMMENT '工作项状态：0 待处理／1 处理中／2 完成／3 失败',
  `box_count` INT NOT NULL DEFAULT 0 COMMENT '检出目标数；0 是结果，不是缺失',
  `claimed_at` TIMESTAMP COMMENT '被 worker 领取的时间',
  `finished_at` TIMESTAMP COMMENT '这一帧识别结束的时间',
  PRIMARY KEY (`item_id`),
  CONSTRAINT `fk_detect_task_item_task_id` FOREIGN KEY (`task_id`) REFERENCES `detect_task` (`task_id`),
  CONSTRAINT `fk_detect_task_item_asset_id` FOREIGN KEY (`asset_id`) REFERENCES `media_asset` (`asset_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci COMMENT='任务工作项表：一个任务持有的一帧及其状态、目标数';

-- ----------------------------------------------------------------------------
-- 表 8/14：detect_object 检测目标表
-- ----------------------------------------------------------------------------
CREATE TABLE `detect_object` (
  `object_id` BIGINT NOT NULL AUTO_INCREMENT COMMENT '检测目标主键',
  `task_id` BIGINT NOT NULL COMMENT '所属任务',
  `asset_id` BIGINT NOT NULL COMMENT '所在帧',
  `frame_id` VARCHAR(32) NOT NULL COMMENT '帧号冗余，便于快查',
  `class_code` VARCHAR(32) NOT NULL COMMENT '类别码',
  `confidence` NUMERIC(5,4) NOT NULL COMMENT '置信度 0–1',
  `x` NUMERIC(8,5) NOT NULL COMMENT '归一化框左上角横坐标',
  `y` NUMERIC(8,5) NOT NULL COMMENT '归一化框左上角纵坐标',
  `w` NUMERIC(8,5) NOT NULL COMMENT '归一化框宽',
  `h` NUMERIC(8,5) NOT NULL COMMENT '归一化框高',
  `track_id` BIGINT COMMENT '同帧去重用的跟踪编号',
  `is_manual` SMALLINT NOT NULL DEFAULT 0 COMMENT '来源：0 自动检测／1 人工补画',
  `review_status` SMALLINT NOT NULL DEFAULT 0 COMMENT '复核状态：0 待复核／1 已确认／2 已修改／3 已驳回',
  `version_no` INT NOT NULL DEFAULT 1 COMMENT '结果版本号，复核一次加一',
  `hard_flag` SMALLINT NOT NULL DEFAULT 0 COMMENT '是否进入难例池：1 是／0 否',
  `hard_reason` VARCHAR(32) COMMENT '进入难例池的原因（low_conf 置信度低／modified 复核时被修改／inconsistent 前后不一致）',
  `reviewed_by` BIGINT COMMENT '复核人',
  `reviewed_at` TIMESTAMP COMMENT '复核时间',
  `created_at` TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '生成时间',
  PRIMARY KEY (`object_id`),
  CONSTRAINT `fk_detect_object_task_id` FOREIGN KEY (`task_id`) REFERENCES `detect_task` (`task_id`),
  CONSTRAINT `fk_detect_object_asset_id` FOREIGN KEY (`asset_id`) REFERENCES `media_asset` (`asset_id`),
  CONSTRAINT `fk_detect_object_class_code` FOREIGN KEY (`class_code`) REFERENCES `species_dict` (`class_code`),
  CONSTRAINT `fk_detect_object_reviewed_by` FOREIGN KEY (`reviewed_by`) REFERENCES `sys_user` (`user_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci COMMENT='检测目标表：一个检测框';

-- ----------------------------------------------------------------------------
-- 表 9/14：dataset 数据集快照表
-- ----------------------------------------------------------------------------
CREATE TABLE `dataset` (
  `dataset_id` BIGINT NOT NULL AUTO_INCREMENT COMMENT '数据集快照主键',
  `snapshot_name` VARCHAR(64) NOT NULL UNIQUE COMMENT '快照名称，如 DS-V3',
  `manifest_path` VARCHAR(512) NOT NULL COMMENT '给人看的清单副本路径',
  `split_ratio` VARCHAR(16) NOT NULL COMMENT '划分比例，如 7:2:1',
  `seed` INT NOT NULL COMMENT '划分种子，同种子同划分（AC-18）',
  `frame_count` INT NOT NULL COMMENT '快照帧数',
  `status` SMALLINT NOT NULL DEFAULT 1 COMMENT '快照状态：0 生成中／1 就绪／2 归档',
  `created_by` BIGINT COMMENT '导出人',
  `created_at` TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '导出时间',
  PRIMARY KEY (`dataset_id`),
  CONSTRAINT `fk_dataset_created_by` FOREIGN KEY (`created_by`) REFERENCES `sys_user` (`user_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci COMMENT='数据集快照表：一次导出的数据集快照';

-- ----------------------------------------------------------------------------
-- 表 10/14：dataset_item 数据集条目表
-- ----------------------------------------------------------------------------
CREATE TABLE `dataset_item` (
  `item_id` BIGINT NOT NULL AUTO_INCREMENT COMMENT '条目主键',
  `dataset_id` BIGINT NOT NULL COMMENT '所属快照',
  `asset_id` BIGINT NOT NULL COMMENT '快照中的一帧',
  `split` SMALLINT NOT NULL COMMENT '集合划分：1 训练／2 验证／3 测试',
  `group_key` VARCHAR(64) COMMENT '相似帧分组，同组不跨集合',
  PRIMARY KEY (`item_id`),
  CONSTRAINT `fk_dataset_item_dataset_id` FOREIGN KEY (`dataset_id`) REFERENCES `dataset` (`dataset_id`),
  CONSTRAINT `fk_dataset_item_asset_id` FOREIGN KEY (`asset_id`) REFERENCES `media_asset` (`asset_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci COMMENT='数据集条目表：快照中的一帧及其归属集合';

-- ----------------------------------------------------------------------------
-- 表 11/14：train_experiment 训练实验表
-- ----------------------------------------------------------------------------
CREATE TABLE `train_experiment` (
  `exp_id` BIGINT NOT NULL AUTO_INCREMENT COMMENT '训练实验主键',
  `exp_name` VARCHAR(64) NOT NULL COMMENT '实验名，如 E3',
  `model_version_id` BIGINT COMMENT '实验产出的模型版本',
  `dataset_snapshot` VARCHAR(128) NOT NULL COMMENT '数据集快照编号',
  `split_ratio` VARCHAR(16) NOT NULL COMMENT '划分比例，如 7:2:1',
  `seed` INT NOT NULL COMMENT '随机种子',
  `epochs` INT NOT NULL COMMENT '训练轮数',
  `batch_size` INT NOT NULL COMMENT '批量大小',
  `lr` NUMERIC(8,6) NOT NULL COMMENT '初始学习率',
  `augment_json` TEXT COMMENT '数据增强配置（JSON）',
  `map50` NUMERIC(5,4) COMMENT 'mAP@0.5',
  `map50_95` NUMERIC(5,4) COMMENT 'mAP@0.5:0.95',
  `recall_avg` NUMERIC(5,4) COMMENT '平均召回率',
  `fps` NUMERIC(6,2) COMMENT '推理帧率',
  `params_m` NUMERIC(6,2) COMMENT '参数量（百万）',
  `is_baseline` SMALLINT NOT NULL DEFAULT 0 COMMENT '是否基线实验：1 是／0 否',
  `note` VARCHAR(255) COMMENT '改进点说明',
  `created_at` TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '记录时间',
  PRIMARY KEY (`exp_id`),
  CONSTRAINT `fk_train_experiment_model_version_id` FOREIGN KEY (`model_version_id`) REFERENCES `model_version` (`model_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci COMMENT='训练实验表：数据集快照、超参与指标';

-- ----------------------------------------------------------------------------
-- 表 12/14：report 检测报告表
-- ----------------------------------------------------------------------------
CREATE TABLE `report` (
  `report_id` BIGINT NOT NULL AUTO_INCREMENT COMMENT '报告主键',
  `report_code` VARCHAR(32) NOT NULL UNIQUE COMMENT '报告编号，规则 RPyyMMdd-序号',
  `period_start` TIMESTAMP NOT NULL COMMENT '统计周期起始（含首日）',
  `period_end` TIMESTAMP NOT NULL COMMENT '统计周期截止（含末日）',
  `template` VARCHAR(16) NOT NULL COMMENT '报告模板：standard 标准／brief 简报（standard 标准模板／brief 简报模板）',
  `basis` VARCHAR(16) NOT NULL COMMENT '统计口径：reviewed 复核后／raw 原始（reviewed 复核后数据／raw 原始数据）',
  `model_version_id` BIGINT COMMENT '生成时生效的模型版本',
  `file_path` VARCHAR(512) COMMENT '报告文档文件路径',
  `status` SMALLINT NOT NULL DEFAULT 0 COMMENT '报告状态：0 生成中／1 就绪／2 失败',
  `error_msg` VARCHAR(255) COMMENT '失败原因',
  `created_by` BIGINT COMMENT '发起人',
  `created_at` TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
  PRIMARY KEY (`report_id`),
  CONSTRAINT `fk_report_model_version_id` FOREIGN KEY (`model_version_id`) REFERENCES `model_version` (`model_id`),
  CONSTRAINT `fk_report_created_by` FOREIGN KEY (`created_by`) REFERENCES `sys_user` (`user_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci COMMENT='检测报告表：一份生成的巡检报告及其文件';

-- ----------------------------------------------------------------------------
-- 表 13/14：sys_message 消息通知表
-- ----------------------------------------------------------------------------
CREATE TABLE `sys_message` (
  `msg_id` BIGINT NOT NULL AUTO_INCREMENT COMMENT '消息主键',
  `msg_type` VARCHAR(32) NOT NULL COMMENT '消息类型：capture_failed 采集失败／task_failed 任务失败／report_done 报告完成',
  `level` SMALLINT NOT NULL DEFAULT 1 COMMENT '消息级别：1 提示／2 警告／3 严重',
  `title` VARCHAR(128) NOT NULL COMMENT '标题',
  `content` VARCHAR(512) COMMENT '正文',
  `target_role` VARCHAR(16) COMMENT '目标角色，空为全体',
  `ref_type` VARCHAR(32) COMMENT '关联对象类型',
  `ref_id` VARCHAR(64) COMMENT '关联对象编号',
  `is_read` SMALLINT NOT NULL DEFAULT 0 COMMENT '阅读状态：0 未读／1 已读',
  `created_at` TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '生成时间',
  PRIMARY KEY (`msg_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci COMMENT='消息通知表：站内消息';

-- ----------------------------------------------------------------------------
-- 表 14/14：sys_log 操作日志表
-- ----------------------------------------------------------------------------
CREATE TABLE `sys_log` (
  `log_id` BIGINT NOT NULL AUTO_INCREMENT COMMENT '日志主键',
  `user_id` BIGINT COMMENT '操作人，系统自动操作可空',
  `module` VARCHAR(32) NOT NULL COMMENT '模块标识',
  `action` VARCHAR(32) NOT NULL COMMENT '动作类型：login 登录／review 复核／activate 上线／param 改参等',
  `target_type` VARCHAR(32) COMMENT '操作对象类型',
  `target_id` VARCHAR(64) COMMENT '操作对象编号',
  `before_value` TEXT COMMENT '变更前值（JSON）',
  `after_value` TEXT COMMENT '变更后值（JSON）',
  `ip` VARCHAR(64) COMMENT '来源 IP',
  `created_at` TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '发生时间',
  PRIMARY KEY (`log_id`),
  CONSTRAINT `fk_sys_log_user_id` FOREIGN KEY (`user_id`) REFERENCES `sys_user` (`user_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci COMMENT='操作日志表：关键操作的审计记录';

-- =============================================================================
-- 表级命名唯一约束（2 个，schema.json 的 unique_constraints）
-- =============================================================================
ALTER TABLE `dataset_item` ADD CONSTRAINT `uq_dataset_item_asset` UNIQUE (`dataset_id`, `asset_id`);
ALTER TABLE `detect_task_item` ADD CONSTRAINT `uq_detect_task_item_asset` UNIQUE (`task_id`, `asset_id`);

-- =============================================================================
-- 命名索引（25 个 = 9 个显式复合/单列索引 + 16 个外键单列索引）
-- =============================================================================
CREATE INDEX `ix_media_asset_file_hash` ON `media_asset` (`file_hash`);
CREATE INDEX `ix_media_asset_captured_at` ON `media_asset` (`captured_at`);
CREATE INDEX `ix_media_asset_session_captured` ON `media_asset` (`session_id`, `captured_at`);
CREATE INDEX `ix_dataset_created_by` ON `dataset` (`created_by`);
CREATE INDEX `ix_detect_task_created_by` ON `detect_task` (`created_by`);
CREATE INDEX `ix_detect_task_model_version_id` ON `detect_task` (`model_version_id`);
CREATE INDEX `ix_report_created_by` ON `report` (`created_by`);
CREATE INDEX `ix_report_model_version_id` ON `report` (`model_version_id`);
CREATE INDEX `ix_sys_log_user_id` ON `sys_log` (`user_id`);
CREATE INDEX `ix_sys_log_created_at` ON `sys_log` (`created_at`);
CREATE INDEX `ix_sys_param_updated_by` ON `sys_param` (`updated_by`);
CREATE INDEX `ix_train_experiment_model_version_id` ON `train_experiment` (`model_version_id`);
CREATE INDEX `ix_dataset_item_dataset_id` ON `dataset_item` (`dataset_id`);
CREATE INDEX `ix_dataset_item_dataset_split` ON `dataset_item` (`dataset_id`, `split`);
CREATE INDEX `ix_dataset_item_asset_id` ON `dataset_item` (`asset_id`);
CREATE INDEX `ix_detect_object_frame_id` ON `detect_object` (`frame_id`);
CREATE INDEX `ix_detect_object_task_id` ON `detect_object` (`task_id`);
CREATE INDEX `ix_detect_object_reviewed_by` ON `detect_object` (`reviewed_by`);
CREATE INDEX `ix_detect_object_task_class` ON `detect_object` (`task_id`, `class_code`);
CREATE INDEX `ix_detect_object_class_code` ON `detect_object` (`class_code`);
CREATE INDEX `ix_detect_object_review_status` ON `detect_object` (`review_status`);
CREATE INDEX `ix_detect_object_asset_id` ON `detect_object` (`asset_id`);
CREATE INDEX `ix_detect_task_item_task_state` ON `detect_task_item` (`task_id`, `state`);
CREATE INDEX `ix_detect_task_item_asset_id` ON `detect_task_item` (`asset_id`);
CREATE INDEX `ix_detect_task_item_task_id` ON `detect_task_item` (`task_id`);

-- ----------------------------------------------------------------------------
-- 种子数据：species_dict 4 行。class_code 的顺序即 labels.txt 的顺序，是契约；
-- 插入顺序决定 species_id 1..4。scripts/init_db.py 只在该 class_code 不存在时插入。
-- ----------------------------------------------------------------------------
INSERT INTO `species_dict`
  (`species_id`, `class_code`, `cn_name`, `latin_name`, `category`, `remark`)
VALUES
  (1, 'holothurian', '海参', 'Apostichopus japonicus', 1, NULL),
  (2, 'strongylocentrotus', '海胆', 'Strongylocentrotus intermedius', 1, NULL),
  (3, 'chlamys', '扇贝', 'Chlamys farreri', 1, NULL),
  (4, 'asterias', '海星', 'Asterias amurensis', 2, '扇贝养殖的主要敌害，密度异常时需人工清除。');

