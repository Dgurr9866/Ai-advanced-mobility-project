terraform {
  required_providers {
    google = {
      source  = "hashicorp/google"
      version = "~> 7.0"
    }
  }
}

provider "google" {
  project = var.project_id
  region  = var.region
  zone    = var.zone
}

# VPC network
resource "google_compute_network" "drone_vpc" {
  name                    = "drone-vpc"
  auto_create_subnetworks = false
}

# Subnet
resource "google_compute_subnetwork" "drone_subnet" {
  name          = "drone-subnet"
  ip_cidr_range = "10.10.0.0/24"
  region        = var.region
  network       = google_compute_network.drone_vpc.id
}

# Public website access
resource "google_compute_firewall" "allow_http" {
  name    = "drone-allow-http"
  network = google_compute_network.drone_vpc.name

  allow {
    protocol = "tcp"
    ports    = ["80"]
  }

  source_ranges = ["0.0.0.0/0"]
  target_tags   = ["drone-server"]
}

# Administrative SSH through Google IAP
resource "google_compute_firewall" "allow_ssh" {
  name    = "drone-allow-ssh"
  network = google_compute_network.drone_vpc.name

  allow {
    protocol = "tcp"
    ports    = ["22"]
  }

  source_ranges = ["35.235.240.0/20"]
  target_tags   = ["drone-server"]
}

# Compute Engine VM
resource "google_compute_instance" "drone_vm" {
  name         = var.instance_name
  machine_type = var.machine_type
  zone         = var.zone

  tags = ["drone-server"]

  boot_disk {
    initialize_params {
      image = "ubuntu-os-cloud/ubuntu-2404-lts-amd64"
      size  = var.disk_size
      type  = "pd-balanced"
    }
  }

  network_interface {
    subnetwork = google_compute_subnetwork.drone_subnet.id

    access_config {
      # Assign an external IP address
    }
  }

  metadata = {
    startup-script = file("${path.module}/scripts/startup.sh")
  }
}