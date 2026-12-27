resource "terraform_data" "imported" {}

import {
  to = terraform_data.imported
  id = "selftest-import"
}
