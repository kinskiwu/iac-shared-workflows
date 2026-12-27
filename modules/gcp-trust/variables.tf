variable "project_id" {
  type        = string
  description = "The Google Cloud project that holds the pools and service accounts."
}

variable "owner_id" {
  type        = string
  description = "The numeric GitHub ID of the repo owner."

  validation {
    condition     = can(regex("^[0-9]+$", var.owner_id))
    error_message = "owner_id must be the numeric GitHub ID, not a login."
  }
}

variable "workflows_repository" {
  type        = string
  default     = "kinskiwu/iac-shared-workflows"
  description = "The owner/name of the repo that holds plan.yml and apply.yml."

  # The value goes into both trust conditions.
  validation {
    condition     = can(regex("^[A-Za-z0-9-]+/[A-Za-z0-9._-]+$", var.workflows_repository))
    error_message = "workflows_repository must be owner/name."
  }
}

variable "targets" {
  type        = map(object({ repository_id = string }))
  description = "One entry per target name, with the numeric ID of the repo that runs it."

  # "<target>-apply" must fit the 30 characters of a service account ID.
  validation {
    condition     = alltrue([for target in keys(var.targets) : can(regex("^[a-z]([a-z0-9-]{0,22}[a-z0-9])?$", target))])
    error_message = "A target name is 1 to 24 characters: lowercase letters, digits and inner hyphens, letter first."
  }

  validation {
    condition     = alltrue([for target in values(var.targets) : can(regex("^[0-9]+$", target.repository_id))])
    error_message = "repository_id must be the numeric GitHub ID, not a name."
  }
}
