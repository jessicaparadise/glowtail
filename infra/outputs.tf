output "patient_health_url" {
  value = "${aws_lambda_function_url.patient.function_url}health"
}