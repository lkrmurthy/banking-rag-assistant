"""ObservabilityStack — CloudWatch dashboards, alarms, SNS alerts.

Alarms:
  - API p95 latency > 6s
  - Lambda errors > 5 in 5 minutes
  - DLQ depth > 0
  - Grounding score avg < 0.80 (custom metric)
  - AI override rate > 15% (custom metric)
"""

import aws_cdk as cdk
import aws_cdk.aws_cloudwatch as cw
import aws_cdk.aws_cloudwatch_actions as cw_actions
import aws_cdk.aws_sns as sns
import aws_cdk.aws_sns_subscriptions as sns_subs
from constructs import Construct

from lib.config.app_config import AppConfig
from lib.stacks.api_stack import ApiStack


class ObservabilityStack(cdk.Stack):

    def __init__(
        self, scope: Construct, stack_id: str, *,
        config: AppConfig,
        api: ApiStack,
        **kwargs,
    ):
        super().__init__(scope, stack_id, **kwargs)

        # ══════════════════ SNS ALERT TOPIC ══════════════════
        self.ops_alert_topic = sns.Topic(
            self, "OpsAlerts",
            topic_name=config.resource_name("ops-alerts"),
            display_name=f"{config.prefix} Operations Alerts",
        )
        self.ops_alert_topic.add_subscription(
            sns_subs.EmailSubscription(config.admin_email)
        )

        alert_action = cw_actions.SnsAction(self.ops_alert_topic)

        # ══════════════════ API LATENCY ALARM ══════════════════
        api_latency_metric = cw.Metric(
            namespace="AWS/ApiGateway",
            metric_name="Latency",
            dimensions_map={
                "ApiName": config.resource_name("api"),
                "Stage": config.instance_name.lower(),
            },
            statistic="p95",
            period=cdk.Duration.minutes(1),
        )

        cw.Alarm(
            self, "ApiLatencyAlarm",
            alarm_name=config.resource_name("api-p95-latency"),
            alarm_description="API p95 latency exceeds 6 seconds",
            metric=api_latency_metric,
            threshold=6000,  # milliseconds
            evaluation_periods=3,
            comparison_operator=cw.ComparisonOperator.GREATER_THAN_THRESHOLD,
            treat_missing_data=cw.TreatMissingData.NOT_BREACHING,
        ).add_alarm_action(alert_action)

        # ══════════════════ QUERY LAMBDA ERRORS ══════════════════
        query_errors_metric = cw.Metric(
            namespace="AWS/Lambda",
            metric_name="Errors",
            dimensions_map={"FunctionName": config.resource_name("query-fn")},
            statistic="Sum",
            period=cdk.Duration.minutes(5),
        )

        cw.Alarm(
            self, "QueryErrorsAlarm",
            alarm_name=config.resource_name("query-errors"),
            alarm_description="Query Lambda errors > 5 in 5 minutes",
            metric=query_errors_metric,
            threshold=5,
            evaluation_periods=1,
            comparison_operator=cw.ComparisonOperator.GREATER_THAN_THRESHOLD,
            treat_missing_data=cw.TreatMissingData.NOT_BREACHING,
        ).add_alarm_action(alert_action)

        # ══════════════════ CUSTOM METRICS (placeholders) ══════════════════
        # These custom metrics are emitted by Lambda code at runtime.
        # The alarms are pre-created so they activate once data flows.

        grounding_metric = cw.Metric(
            namespace=f"{config.prefix}/RAG",
            metric_name="GroundingScoreAvg",
            statistic="Average",
            period=cdk.Duration.minutes(5),
        )

        cw.Alarm(
            self, "GroundingAlarm",
            alarm_name=config.resource_name("grounding-score-low"),
            alarm_description="Average grounding score below 0.80",
            metric=grounding_metric,
            threshold=0.80,
            evaluation_periods=2,
            comparison_operator=cw.ComparisonOperator.LESS_THAN_THRESHOLD,
            treat_missing_data=cw.TreatMissingData.NOT_BREACHING,
        ).add_alarm_action(alert_action)

        override_metric = cw.Metric(
            namespace=f"{config.prefix}/RAG",
            metric_name="AiOverrideRate",
            statistic="Average",
            period=cdk.Duration.hours(24),
        )

        cw.Alarm(
            self, "OverrideRateAlarm",
            alarm_name=config.resource_name("ai-override-rate-high"),
            alarm_description="AI override rate exceeds 15%",
            metric=override_metric,
            threshold=0.15,
            evaluation_periods=7,
            comparison_operator=cw.ComparisonOperator.GREATER_THAN_THRESHOLD,
            treat_missing_data=cw.TreatMissingData.NOT_BREACHING,
        ).add_alarm_action(alert_action)

        pii_in_logs_metric = cw.Metric(
            namespace=f"{config.prefix}/RAG",
            metric_name="PiiInLogsDetected",
            statistic="Sum",
            period=cdk.Duration.hours(1),
        )

        cw.Alarm(
            self, "PiiInLogsAlarm",
            alarm_name=config.resource_name("pii-in-logs"),
            alarm_description="PII detected in log files — critical",
            metric=pii_in_logs_metric,
            threshold=0,
            evaluation_periods=1,
            comparison_operator=cw.ComparisonOperator.GREATER_THAN_THRESHOLD,
            treat_missing_data=cw.TreatMissingData.NOT_BREACHING,
        ).add_alarm_action(alert_action)

        vault_denied_metric = cw.Metric(
            namespace=f"{config.prefix}/RAG",
            metric_name="VaultAccessDenied",
            statistic="Sum",
            period=cdk.Duration.minutes(5),
        )

        cw.Alarm(
            self, "VaultAccessDeniedAlarm",
            alarm_name=config.resource_name("vault-access-denied"),
            alarm_description="Unauthorised PII vault access attempt",
            metric=vault_denied_metric,
            threshold=0,
            evaluation_periods=1,
            comparison_operator=cw.ComparisonOperator.GREATER_THAN_THRESHOLD,
            treat_missing_data=cw.TreatMissingData.NOT_BREACHING,
        ).add_alarm_action(alert_action)

        # ══════════════════ DASHBOARD ══════════════════
        dashboard = cw.Dashboard(
            self, "MainDashboard",
            dashboard_name=config.resource_name("dashboard"),
        )

        dashboard.add_widgets(
            cw.TextWidget(
                markdown=f"# {config.prefix.upper()} Banking RAG — Operations Dashboard",
                width=24, height=1,
            ),
            cw.GraphWidget(
                title="API Latency (p95 ms)",
                left=[api_latency_metric],
                width=8, height=6,
            ),
            cw.GraphWidget(
                title="Query Lambda Errors",
                left=[query_errors_metric],
                width=8, height=6,
            ),
            cw.GraphWidget(
                title="Grounding Score (Avg)",
                left=[grounding_metric],
                width=8, height=6,
            ),
        )

        # ══════════════════ OUTPUTS ══════════════════
        cdk.CfnOutput(self, "DashboardUrl",
            value=f"https://{config.aws_region}.console.aws.amazon.com/cloudwatch/home?"
                  f"region={config.aws_region}#dashboards:name={config.resource_name('dashboard')}")
        cdk.CfnOutput(self, "OpsAlertTopicArn", value=self.ops_alert_topic.topic_arn)
