# Deliberately HARDWIRED to LocalStack: cannot target a real AWS account.
# Use a separate, reviewed provider configuration if ever deploying to AWS.
provider "aws" {
  region                      = var.region
  access_key                  = "test"
  secret_key                  = "test"
  skip_credentials_validation = true
  skip_metadata_api_check     = true
  skip_region_validation      = true
  skip_requesting_account_id  = true
  s3_use_path_style           = true

  endpoints {
    ec2 = "http://127.0.0.1:4566"
    eks = "http://127.0.0.1:4566"
    iam = "http://127.0.0.1:4566"
    ecr = "http://127.0.0.1:4566"
    s3  = "http://127.0.0.1:4566"
    sts = "http://127.0.0.1:4566"
  }
}
