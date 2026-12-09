# VM layer (PDF 3.1: Terraform provisions virtual machines). Disabled by default so `terraform plan`
# of the existing EKS stack is unchanged; enable with -var manage_vms=true.
variable "manage_vms" {
  type        = bool
  default     = false
  description = "Provision the Jenkins and extra worker VMs."
}

variable "vm_worker_count" {
  type    = number
  default = 1
}

variable "vm_ami" {
  type        = string
  default     = "ami-ff0fea8310f3"
  description = "LocalStack AMI id; list them with: aws --endpoint-url http://localhost:4566 ec2 describe-images"
}

variable "vm_instance_type" {
  type    = string
  default = "t3.medium"
}

resource "aws_instance" "jenkins" {
  count                  = var.manage_vms ? 1 : 0
  ami                    = var.vm_ami
  instance_type          = var.vm_instance_type
  subnet_id              = aws_subnet.az_a.id
  vpc_security_group_ids = [aws_security_group.eks.id]
  tags                   = { Name = "${var.project}-jenkins", Role = "jenkins", Project = var.project }
}

resource "aws_instance" "worker" {
  count                  = var.manage_vms ? var.vm_worker_count : 0
  ami                    = var.vm_ami
  instance_type          = var.vm_instance_type
  subnet_id              = aws_subnet.az_b.id
  vpc_security_group_ids = [aws_security_group.eks.id]
  tags                   = { Name = "${var.project}-worker-${count.index}", Role = "k8s-worker", Project = var.project }
}

output "vm_private_ips" {
  value = {
    jenkins = aws_instance.jenkins[*].private_ip
    workers = aws_instance.worker[*].private_ip
  }
}

# Terraform -> Ansible hand-off:  terraform output -raw ansible_inventory > ../ansible/inventory/generated.ini
output "ansible_inventory" {
  value = templatefile("${path.module}/inventory.tftpl", {
    jenkins = aws_instance.jenkins[*].private_ip
    workers = aws_instance.worker[*].private_ip
  })
}
