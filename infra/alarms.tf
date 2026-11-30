# Trips when the patient throws even one error
resource "aws_cloudwatch_metric_alarm" "patient_errors" {
  alarm_name          = "glowtail-patient-errors"
  alarm_description   = "The patient Lambda threw an error"
  namespace           = "AWS/Lambda"
  metric_name         = "Errors"
  statistic           = "Sum"
  period              = 60
  evaluation_periods  = 1
  threshold           = 1
  comparison_operator = "GreaterThanOrEqualToThreshold"
  treat_missing_data  = "notBreaching"

  dimensions = {
    FunctionName = aws_lambda_function.patient.function_name
  }
}

# Trips when Route 53 says the patient is unhealthy
resource "aws_cloudwatch_metric_alarm" "patient_health" {
  alarm_name          = "glowtail-patient-health"
  alarm_description   = "Route 53 says the patient's /health page is failing"
  namespace           = "AWS/Route53"
  metric_name         = "HealthCheckStatus"
  statistic           = "Minimum"
  period              = 60
  evaluation_periods  = 1
  threshold           = 1
  comparison_operator = "LessThanThreshold"
  treat_missing_data  = "notBreaching"

  dimensions = {
    HealthCheckId = aws_route53_health_check.patient.id
  }
}