variable "alert_email" {
  description = "Where Glowtail sends incident emails"
  type        = string
  default     = "jessica.paradise@protonmail.com"
}

variable "patient_healthy" {
  description = "Set to false to make the patient's /health page fail"
  type        = bool
  default     = false
}