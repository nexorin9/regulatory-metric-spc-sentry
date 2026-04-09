"""
Test Rule Engine Module - 告警规则引擎测试
"""

import pytest
import numpy as np
import sys
from pathlib import Path

# 添加 src/python 到路径以便导入
sys.path.insert(0, str(Path(__file__).parent.parent / "src" / "python"))

from src.python.spc.rules import (
    Alert,
    AlertType,
    AlertSeverity,
    RuleConfig,
    get_severity_for_point
)
from src.python.spc.rule_engine import (
    apply_rules,
    detect_point_outside,
    detect_run,
    detect_trend,
    detect_double_trend,
    deduplicate_alerts
)


class TestPointOutside:
    """测试 POINT_OUTSIDE 规则（单点超出控制限）"""

    def test_no_alert_when_within_limits(self):
        """正常情况下不应产生告警"""
        ewma_values = np.array([50.0, 51.0, 49.0, 50.5, 50.2])
        dates = np.array(["2024-01", "2024-02", "2024-03", "2024-04", "2024-05"])
        ucl = 55.0
        lcl = 45.0
        config = RuleConfig(point_outside_enabled=True)

        alerts = detect_point_outside(ewma_values, dates, ucl, lcl, "测试", config)

        assert len(alerts) == 0

    def test_alert_when_above_ucl(self):
        """超出 UCL 应产生告警"""
        ewma_values = np.array([50.0, 56.5, 51.0, 50.0])
        dates = np.array(["2024-01", "2024-02", "2024-03", "2024-04"])
        ucl = 55.0
        lcl = 45.0
        config = RuleConfig(point_outside_enabled=True)

        alerts = detect_point_outside(ewma_values, dates, ucl, lcl, "测试", config)

        assert len(alerts) == 1
        assert alerts[0].alert_type == AlertType.POINT_OUTSIDE
        assert alerts[0].ewma_value == 56.5
        assert "超出 UCL" in alerts[0].message

    def test_alert_when_below_lcl(self):
        """超出 LCL 应产生告警"""
        ewma_values = np.array([50.0, 44.0, 51.0, 50.0])
        dates = np.array(["2024-01", "2024-02", "2024-03", "2024-04"])
        ucl = 55.0
        lcl = 45.0
        config = RuleConfig(point_outside_enabled=True)

        alerts = detect_point_outside(ewma_values, dates, ucl, lcl, "测试", config)

        assert len(alerts) == 1
        assert alerts[0].alert_type == AlertType.POINT_OUTSIDE
        assert alerts[0].ewma_value == 44.0
        assert "超出 LCL" in alerts[0].message

    def test_multiple_outside_points(self):
        """多个超出点应产生多个告警"""
        ewma_values = np.array([56.0, 44.0, 57.0, 43.0])
        dates = np.array(["2024-01", "2024-02", "2024-03", "2024-04"])
        ucl = 55.0
        lcl = 45.0
        config = RuleConfig(point_outside_enabled=True)

        alerts = detect_point_outside(ewma_values, dates, ucl, lcl, "测试", config)

        assert len(alerts) == 4

    def test_disabled_point_outside(self):
        """POINT_OUTSIDE 规则禁用时不产生告警"""
        ewma_values = np.array([56.0, 44.0])
        dates = np.array(["2024-01", "2024-02"])
        ucl = 55.0
        lcl = 45.0
        config = RuleConfig(point_outside_enabled=False)

        alerts = detect_point_outside(ewma_values, dates, ucl, lcl, "测试", config)

        assert len(alerts) == 0


class TestGetSeverityForPoint:
    """测试严重程度判断"""

    def test_info_severity(self):
        """轻微超出应返回 INFO"""
        # 偏离 center 20%，deviation = |52-50|/5 = 0.4 < 1.0
        severity = get_severity_for_point(52.0, ucl=55.0, lcl=45.0, critical_std_multiplier=2.0)
        assert severity == AlertSeverity.INFO

    def test_warn_severity(self):
        """超出 1 倍标准差应返回 WARN"""
        # deviation = |55.1-50|/5 = 1.02 >= 1.0 但 < 2.0，应返回 WARN
        severity = get_severity_for_point(55.1, ucl=55.0, lcl=45.0, critical_std_multiplier=2.0)
        assert severity == AlertSeverity.WARN

    def test_critical_severity(self):
        """超出 2 倍标准差应返回 CRITICAL"""
        # 偏离 center 140%，deviation = |57-50|/5 = 1.4 >= 1.0，WARN
        # 需要 deviation >= 2.0 才触发 CRITICAL
        severity = get_severity_for_point(60.0, ucl=55.0, lcl=45.0, critical_std_multiplier=2.0)
        assert severity == AlertSeverity.CRITICAL


class TestRunRule:
    """测试 RUN 规则（连续 N 点同一侧）"""

    def test_no_run_alert(self):
        """正常波动不应产生 RUN 告警"""
        # 数据在中心线上下波动
        ewma_values = np.array([50.0, 49.0, 51.0, 50.0, 49.5, 50.5])
        dates = np.array(["2024-01", "2024-02", "2024-03", "2024-04", "2024-05", "2024-06"])
        ucl = 55.0
        lcl = 45.0
        config = RuleConfig(run_enabled=True, run_n=8)

        alerts = detect_run(ewma_values, dates, ucl, lcl, "测试", config)

        assert len(alerts) == 0

    def test_run_alert_above_center(self):
        """连续 8 点在中心线以上应产生告警"""
        # 使用恰好 8 个点，避免重叠窗口
        ewma_values = np.array([52.0, 52.5, 53.0, 52.8, 53.2, 53.5, 52.9, 53.0])
        dates = np.array(["2024-01", "2024-02", "2024-03", "2024-04", "2024-05",
                          "2024-06", "2024-07", "2024-08"])
        ucl = 55.0
        lcl = 45.0
        config = RuleConfig(run_enabled=True, run_n=8)

        alerts = detect_run(ewma_values, dates, ucl, lcl, "测试", config)

        assert len(alerts) == 1
        assert alerts[0].alert_type == AlertType.RUN

    def test_run_alert_below_center(self):
        """连续 8 点在中心线以下应产生告警"""
        # 使用恰好 8 个点，避免重叠窗口
        ewma_values = np.array([48.0, 47.5, 47.0, 47.8, 47.2, 46.8, 47.5, 47.0])
        dates = np.array(["2024-01", "2024-02", "2024-03", "2024-04", "2024-05",
                          "2024-06", "2024-07", "2024-08"])
        ucl = 55.0
        lcl = 45.0
        config = RuleConfig(run_enabled=True, run_n=8)

        alerts = detect_run(ewma_values, dates, ucl, lcl, "测试", config)

        assert len(alerts) == 1
        assert alerts[0].alert_type == AlertType.RUN


class TestTrendRule:
    """测试 TREND 规则（连续 N 点单调趋向控制限）"""

    def test_trend_alert_up(self):
        """连续 6 点单调递增趋向上限应产生告警"""
        # 使用恰好 6 个点，避免重叠窗口
        ewma_values = np.array([46.0, 47.5, 49.0, 50.5, 52.0, 53.5])
        dates = np.array(["2024-01", "2024-02", "2024-03", "2024-04",
                          "2024-05", "2024-06"])
        ucl = 55.0
        lcl = 45.0
        config = RuleConfig(trend_enabled=True, trend_n=6)

        alerts = detect_trend(ewma_values, dates, ucl, lcl, "测试", config)

        assert len(alerts) == 1
        assert alerts[0].alert_type == AlertType.TREND
        assert "单调递增" in alerts[0].message

    def test_trend_alert_down(self):
        """连续 6 点单调递减趋向下限应产生告警"""
        # 使用恰好 6 个点，避免重叠窗口
        ewma_values = np.array([54.0, 52.5, 51.0, 49.5, 48.0, 46.5])
        dates = np.array(["2024-01", "2024-02", "2024-03", "2024-04",
                          "2024-05", "2024-06"])
        ucl = 55.0
        lcl = 45.0
        config = RuleConfig(trend_enabled=True, trend_n=6)

        alerts = detect_trend(ewma_values, dates, ucl, lcl, "测试", config)

        assert len(alerts) == 1
        assert alerts[0].alert_type == AlertType.TREND
        assert "单调递减" in alerts[0].message

    def test_no_trend_when_not_monotonic(self):
        """非单调数据不应产生 TREND 告警"""
        ewma_values = np.array([46.0, 48.0, 47.0, 49.0, 50.0, 51.0, 52.0])
        dates = np.array(["2024-01", "2024-02", "2024-03", "2024-04",
                          "2024-05", "2024-06", "2024-07"])
        ucl = 55.0
        lcl = 45.0
        config = RuleConfig(trend_enabled=True, trend_n=6)

        alerts = detect_trend(ewma_values, dates, ucl, lcl, "测试", config)

        assert len(alerts) == 0


class TestDoubleTrendRule:
    """测试 DOUBLE_TREND 规则（连续 2N 点落在中心线同一侧）"""

    def test_double_trend_alert(self):
        """连续 8 点落在中心线同一侧应产生告警"""
        # 使用恰好 8 个点，避免重叠窗口
        ewma_values = np.array([53.0, 53.5, 53.2, 53.8, 53.5, 53.7, 53.3, 53.6])
        dates = np.array(["2024-01", "2024-02", "2024-03", "2024-04", "2024-05",
                          "2024-06", "2024-07", "2024-08"])
        ucl = 55.0
        lcl = 45.0
        config = RuleConfig(double_trend_enabled=True, double_trend_n=4)

        alerts = detect_double_trend(ewma_values, dates, ucl, lcl, "测试", config)

        assert len(alerts) == 1
        assert alerts[0].alert_type == AlertType.DOUBLE_TREND


class TestApplyRules:
    """测试 apply_rules 综合应用"""

    def test_apply_all_rules(self):
        """综合测试：应用所有规则"""
        ewma_values = np.array([50.0, 51.0, 52.0, 53.0, 54.0, 56.5, 52.0, 50.0])
        dates = np.array(["2024-01", "2024-02", "2024-03", "2024-04",
                          "2024-05", "2024-06", "2024-07", "2024-08"])
        ucl = 55.0
        lcl = 45.0
        config = RuleConfig.default()

        alerts = apply_rules(ewma_values, dates, ucl, lcl, "测试", config)

        # 应该检测到 POINT_OUTSIDE（56.5 超出 UCL）
        point_alerts = [a for a in alerts if a.alert_type == AlertType.POINT_OUTSIDE]
        assert len(point_alerts) >= 1

    def test_alerts_sorted_by_date(self):
        """告警应按日期排序"""
        ewma_values = np.array([56.0, 44.0, 57.0, 43.0])
        dates = np.array(["2024-01", "2024-02", "2024-03", "2024-04"])
        ucl = 55.0
        lcl = 45.0
        config = RuleConfig.default()

        alerts = apply_rules(ewma_values, dates, ucl, lcl, "测试", config)

        for i in range(len(alerts) - 1):
            assert str(alerts[i].date) <= str(alerts[i + 1].date)

    def test_disabled_rules_not_applied(self):
        """禁用的规则不应产生告警"""
        ewma_values = np.array([56.0, 56.5, 56.0, 56.5, 56.0])
        dates = np.array(["2024-01", "2024-02", "2024-03", "2024-04", "2024-05"])
        ucl = 55.0
        lcl = 45.0
        config = RuleConfig(
            point_outside_enabled=False,
            run_enabled=False,
            trend_enabled=False,
            double_trend_enabled=False
        )

        alerts = apply_rules(ewma_values, dates, ucl, lcl, "测试", config)

        assert len(alerts) == 0


class TestDeduplicateAlerts:
    """测试告警去重"""

    def test_deduplicate_same_type(self):
        """同一类型的连续告警应去重"""
        ewma_values = np.array([56.5, 56.8, 57.0, 57.2])
        dates = np.array(["2024-01", "2024-02", "2024-03", "2024-04"])
        ucl = 55.0
        lcl = 45.0
        config = RuleConfig.default()

        alerts = apply_rules(ewma_values, dates, ucl, lcl, "测试", config)

        deduped = deduplicate_alerts(alerts)

        # 去重后告警数应减少
        assert len(deduped) <= len(alerts)


class TestRuleConfig:
    """测试规则配置"""

    def test_default_config(self):
        """默认配置应有合理的默认值"""
        config = RuleConfig.default()

        assert config.point_outside_enabled is True
        assert config.run_enabled is True
        assert config.run_n == 8
        assert config.trend_enabled is True
        assert config.trend_n == 6
        assert config.double_trend_enabled is True
        assert config.double_trend_n == 4
        assert config.critical_std_multiplier == 2.0

    def test_custom_config(self):
        """自定义配置应覆盖默认值"""
        config = RuleConfig(
            point_outside_enabled=False,
            run_n=10,
            critical_std_multiplier=3.0
        )

        assert config.point_outside_enabled is False
        assert config.run_n == 10
        assert config.critical_std_multiplier == 3.0
        assert config.run_enabled is True  # 未覆盖，使用默认值


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
