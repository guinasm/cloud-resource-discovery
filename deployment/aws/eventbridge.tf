# Scheduled discovery mode. Disabled by default (var.schedule_enabled) until
# at least one collector is registered, so it does not fire against an empty
# collector set.

resource "aws_cloudwatch_event_rule" "scheduled_discovery" {
  name                = "${var.project}-${var.environment}-scheduled-discovery"
  description         = "Triggers a full scheduled CRD discovery run."
  schedule_expression = var.schedule_expression
  state               = var.schedule_enabled ? "ENABLED" : "DISABLED"
}

resource "aws_cloudwatch_event_target" "scheduled_discovery" {
  rule = aws_cloudwatch_event_rule.scheduled_discovery.name
  arn  = aws_lambda_function.discovery.arn
}

resource "aws_lambda_permission" "allow_eventbridge" {
  statement_id  = "AllowExecutionFromEventBridge"
  action        = "lambda:InvokeFunction"
  function_name = aws_lambda_function.discovery.function_name
  principal     = "events.amazonaws.com"
  source_arn    = aws_cloudwatch_event_rule.scheduled_discovery.arn
}
