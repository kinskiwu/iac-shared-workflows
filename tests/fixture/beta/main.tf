terraform {
  required_version = ">= 1.13"
}

resource "terraform_data" "single" {
  input = "beta"
}
