pipeline {
    agent any

    options {
        skipDefaultCheckout(true)
    }

    environment {
        TEST_DATABASE_URL = 'postgresql+psycopg://smartcampus:smartcampus@localhost:5432/smartcampus_test'
    }

    stages {
        stage('Checkout') {
            steps {
                checkout scm
            }
        }

        stage('Build') {
            steps {
                script {
                    dir('backend') {
                        run('python3 -m venv .venv', 'python -m venv .venv')
                        run('.venv/bin/python -m pip install -r requirements-dev.txt',
                            '.venv\\Scripts\\python -m pip install -r requirements-dev.txt')
                        run('.venv/bin/python -m compileall -q src',
                            '.venv\\Scripts\\python -m compileall -q src')
                    }
                    dir('frontend') {
                        run('npm ci', 'npm ci')
                        run('npm run build', 'npm run build')
                    }
                }
            }
        }

        stage('Test') {
            steps {
                script {
                    dir('backend') {
                        run('.venv/bin/python -m pytest', '.venv\\Scripts\\python -m pytest')
                    }
                }
            }
        }
    }
}

def run(String linuxCommand, String windowsCommand) {
    if (isUnix()) {
        sh linuxCommand
    } else {
        bat windowsCommand
    }
}
