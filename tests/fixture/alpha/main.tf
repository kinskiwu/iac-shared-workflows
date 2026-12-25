terraform {
  required_version = ">= 1.13"
}

resource "terraform_data" "single" {
  input = "alpha"
}

resource "terraform_data" "pair" {
  for_each = toset(["left", "right"])
  input    = each.key
}
