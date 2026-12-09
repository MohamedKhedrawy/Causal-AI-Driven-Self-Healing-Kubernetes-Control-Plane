resource "aws_eks_cluster" "main" {
  name     = var.cluster_name
  role_arn = aws_iam_role.eks_cluster.arn
  vpc_config {
    subnet_ids              = [aws_subnet.az_a.id, aws_subnet.az_b.id]
    security_group_ids      = [aws_security_group.eks.id]
    endpoint_public_access  = true
    endpoint_private_access = false
  }
  depends_on = [aws_iam_role_policy_attachment.cluster]
  tags       = { Project = var.project, Environment = "localstack" }
}

resource "aws_eks_node_group" "workers" {
  count           = var.manage_node_group ? 1 : 0
  cluster_name    = aws_eks_cluster.main.name
  node_group_name = "${var.project}-workers"
  node_role_arn   = aws_iam_role.eks_nodes.arn
  subnet_ids      = [aws_subnet.az_a.id, aws_subnet.az_b.id]
  instance_types  = [var.node_instance_type]
  capacity_type   = "ON_DEMAND"
  scaling_config {
    desired_size = var.node_count
    min_size     = 1
    max_size     = 3
  }
  labels = { environment = "localstack", workload = "research" }
  depends_on = [
    aws_iam_role_policy_attachment.worker,
    aws_iam_role_policy_attachment.cni,
    aws_iam_role_policy_attachment.ecr_read,
  ]
  tags = { Project = var.project }
}
