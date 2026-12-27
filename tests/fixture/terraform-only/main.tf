# OpenTofu has no store block, so a job that plans this root ran Terraform.
resource "terraform_data" "single" {
  store {
    input = "terraform-only"
  }
}
