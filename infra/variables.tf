variable "alert_email" {
  description = "Where Glowtail sends incident emails"
  type        = string
  default     = "jessica.paradise@protonmail.com"
}

variable "patient_healthy" {
  description = "Set to false to make the patient's /health page fail"
  type        = bool
  default     = true
}

variable "bedrock_model_id" {
  description = "The Claude inference profile the responder calls"
  type        = string
  default     = "us.anthropic.claude-haiku-4-5-20251001-v1:0"
}