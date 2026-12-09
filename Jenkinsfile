// Optional: run on an external Jenkins agent with Docker and Terraform installed.
// Does NOT run a Jenkins server inside the 11 GiB Kubernetes cluster.
pipeline {
    agent any
    stages {
        stage('Python syntax') {
            steps { sh 'python3 -m py_compile benchmark/app.py' }
        }
        stage('Benchmark smoke tests') {
            steps { sh 'python3 -m unittest discover -s tests -v' }
        }
        stage('Terraform formatting') {
            steps { sh 'terraform -chdir=terraform fmt -check -recursive' }
        }
        stage('Terraform static validate') {
            steps {
                sh 'terraform -chdir=terraform init -backend=false -input=false'
                sh 'terraform -chdir=terraform validate'
            }
        }
        stage('Controller safety and Helm templates') {
            steps {
                sh '(cd research/actor && go test ./...)'
                sh 'helm lint helm/observability-lite --set tracing.enabled=true --set grafana.enabled=true'
                sh 'helm lint helm/research-components --set brain.enabled=true --set brain.image=test --set actor.enabled=true --set actor.image=test'
            }
        }
        stage('Causal modules and experiment harness') {
            steps {
                sh 'python3 -m py_compile research/brain/*.py experiments/*.py'
                sh 'python3 experiments/run_matrix.py --runs 3 --dry'
            }
        }
        stage('Chaos manifests') {
            steps {
                sh "python3 -c \"import yaml,glob; [list(yaml.safe_load_all(open(f))) for f in glob.glob('chaos/*.yaml')]; print('chaos manifests parse')\""
            }
        }
        stage('Build Causal Brain image') {
            steps { sh 'docker build -t causal-brain-ci:latest research/brain/' }
        }
        stage('Build smoke-test image') {
            steps { sh 'docker build -t causal-benchmark-ci:latest benchmark/' }
        }
        stage('Deploy research components (manual approval)') {
            when { branch 'main' }
            steps {
                input message: 'Deploy brain and actor to the lab cluster?'
                sh './scripts/build-research.sh && ./scripts/research.sh'
            }
        }
    }
}
