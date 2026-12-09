resource "aws_ecr_repository" "images" {
  for_each             = toset(["benchmark", "causal-brain", "actor"])
  name                 = "${var.project}/${each.key}"
  image_tag_mutability = "MUTABLE"
  force_delete         = true
  image_scanning_configuration { scan_on_push = false }
  tags = { Project = var.project }
}

# LocalStack-simulated S3; export publication experiment files to host storage too.
resource "aws_s3_bucket" "research_results" {
  bucket        = "${var.project}-experiment-results"
  force_destroy = true
  tags          = { Project = var.project }
}
