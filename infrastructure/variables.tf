variable "project_id" {
    description = "Google Cloud project ID"}
    type        = string
    }

variable "region" {
    type    = string
    default = "us-east1"
    }

variable "zone" {
    type    = string
    default = "us-east1-b"

    }

variable "machine_type" {
    type        =  string
    default     = "drone-simulator-vm"
    }

variable "disk_size" {
    type    = number
    default = 30

   }