# Route 53 visits the patient's /health page from around the world
resource "aws_route53_health_check" "patient" {
  type              = "HTTPS"
  fqdn              = trimsuffix(trimprefix(aws_lambda_function_url.patient.function_url, "https://"), "/")
  port              = 443
  resource_path     = "/health"
  enable_sni        = true
  request_interval  = 30
  failure_threshold = 3

  tags = {
    Name = "glowtail-patient-health"
  }
}