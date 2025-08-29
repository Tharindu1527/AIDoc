# Makefile - DocTalk AI Development Commands

.PHONY: help install dev-install test lint format run docker-build docker-run clean setup-env

# Colors for output
RED = \033[0;31m]
GREEN = \033[0;32m]
YELLOW = \033[1;33m]
BLUE = \033[0;34m]
PURPLE = \033[0;35m]
CYAN = \033[0;36m]
WHITE = \033[1;37m]
NC = \033[0m] # No Color

# Default target
help: ## Show this help message
	@echo "$(CYAN)DocTalk AI - Development Commands$(NC)"
	@echo "=================================="
	@echo ""
	@grep -E '^[a-zA-Z_-]+:.*?## .*$' $(MAKEFILE_LIST) | sort | awk 'BEGIN {FS = ":.*?## "}; {printf "$(GREEN)%-20s$(NC) %s\n", $1, $2}'

# Python Environment Setup
install: ## Install production dependencies
	@echo "$(BLUE)Installing production dependencies...$(NC)"
	pip install -r requirements.txt

dev-install: ## Install development dependencies
	@echo "$(BLUE)Installing development dependencies...$(NC)"
	pip install -r requirements.txt
	pip install -e ".[dev]"
	@echo "$(GREEN)Development environment ready!$(NC)"

# Testing
test: ## Run all tests
	@echo "$(BLUE)Running tests...$(NC)"
	python -m pytest tests/ -v --tb=short

test-coverage: ## Run tests with coverage report
	@echo "$(BLUE)Running tests with coverage...$(NC)"
	python -m pytest tests/ --cov=. --cov-report=html --cov-report=term
	@echo "$(GREEN)Coverage report generated in htmlcov/$(NC)"

test-unit: ## Run only unit tests
	@echo "$(BLUE)Running unit tests...$(NC)"
	python -m pytest tests/ -m "unit" -v

test-integration: ## Run only integration tests
	@echo "$(BLUE)Running integration tests...$(NC)"
	python -m pytest tests/ -m "integration" -v

test-watch: ## Run tests in watch mode
	@echo "$(BLUE)Running tests in watch mode...$(NC)"
	python -m pytest tests/ -f

# Code Quality
lint: ## Run linting checks
	@echo "$(BLUE)Running linting checks...$(NC)"
	flake8 . --exclude=venv,build,dist --max-line-length=100
	isort . --check-only --diff

format: ## Format code
	@echo "$(BLUE)Formatting code...$(NC)"
	black . --line-length=100
	isort .
	@echo "$(GREEN)Code formatted successfully!$(NC)"

format-check: ## Check code formatting
	@echo "$(BLUE)Checking code formatting...$(NC)"
	black . --check --line-length=100
	isort . --check-only

# Application Running
run: ## Run the application locally
	@echo "$(BLUE)Starting DocTalk AI server...$(NC)"
	@echo "$(YELLOW)Available at: http://localhost:8000$(NC)"
	@echo "$(YELLOW)Demo at: http://localhost:8000/demo$(NC)"
	@echo "$(YELLOW)API docs at: http://localhost:8000/docs$(NC)"
	python main.py

dev: ## Run in development mode with auto-reload
	@echo "$(BLUE)Starting development server...$(NC)"
	uvicorn main:app --reload --host 0.0.0.0 --port 8000

# Database
db-setup: ## Setup MongoDB connection test
	@echo "$(BLUE)Testing database connection...$(NC)"
	python -c "from main import DatabaseManager; import asyncio; asyncio.run(DatabaseManager().connect()); print('Database connection successful!')"

db-reset: ## Reset database (WARNING: Deletes all data)
	@echo "$(RED)WARNING: This will delete all appointment data!$(NC)"
	@read -p "Are you sure? [y/N] " -n 1 -r; \
	echo; \
	if [[ $REPLY =~ ^[Yy]$ ]]; then \
		python -c "import pymongo; client = pymongo.MongoClient('mongodb://localhost:27017'); client.drop_database('doctalk_ai'); print('Database reset complete!')"; \
	else \
		echo "Database reset cancelled."; \
	fi

# Docker Commands
docker-build: ## Build Docker images
	@echo "$(BLUE)Building Docker images...$(NC)"
	docker-compose build --no-cache
	@echo "$(GREEN)Docker images built successfully!$(NC)"

docker-run: ## Run with Docker Compose
	@echo "$(BLUE)Starting DocTalk AI with Docker...$(NC)"
	docker-compose up -d
	@echo "$(GREEN)Services started!$(NC)"
	@echo "$(YELLOW)Backend: http://localhost:8000$(NC)"
	@echo "$(YELLOW)Frontend: http://localhost:3000$(NC)"
	@echo "$(YELLOW)MongoDB: mongodb://localhost:27017$(NC)"

docker-stop: ## Stop Docker services
	@echo "$(BLUE)Stopping Docker services...$(NC)"
	docker-compose down
	@echo "$(GREEN)Services stopped!$(NC)"

docker-logs: ## View Docker logs
	@echo "$(BLUE)Viewing Docker logs...$(NC)"
	docker-compose logs -f --tail=100

docker-clean: ## Clean Docker resources
	@echo "$(BLUE)Cleaning Docker resources...$(NC)"
	docker-compose down -v --remove-orphans
	docker system prune -f
	@echo "$(GREEN)Docker cleanup complete!$(NC)"

# Development Environment
setup-env: ## Setup environment file
	@if [ ! -f .env ]; then \
		echo "$(BLUE)Creating .env file from template...$(NC)"; \
		cp .env.example .env; \
		echo "$(YELLOW)Please edit .env file with your API keys:$(NC)"; \
		echo "$(YELLOW)- DEEPGRAM_API_KEY$(NC)"; \
		echo "$(YELLOW)- GEMINI_API_KEY$(NC)"; \
		echo "$(YELLOW)- ELEVENLABS_API_KEY$(NC)"; \
	else \
		echo "$(GREEN).env file already exists$(NC)"; \
	fi

check-env: ## Check if required environment variables are set
	@echo "$(BLUE)Checking environment variables...$(NC)"
	@python -c "import os; from dotenv import load_dotenv; load_dotenv(); \
	required = ['DEEPGRAM_API_KEY', 'GEMINI_API_KEY', 'ELEVENLABS_API_KEY']; \
	missing = [k for k in required if not os.getenv(k)]; \
	print('✓ All required API keys are set!' if not missing else f'✗ Missing: {missing}')"

# Frontend Commands
frontend-install: ## Install frontend dependencies
	@echo "$(BLUE)Installing frontend dependencies...$(NC)"
	cd frontend && npm install
	@echo "$(GREEN)Frontend dependencies installed!$(NC)"

frontend-build: ## Build frontend for production
	@echo "$(BLUE)Building frontend...$(NC)"
	cd frontend && npm run build
	@echo "$(GREEN)Frontend built successfully!$(NC)"

frontend-dev: ## Start frontend development server
	@echo "$(BLUE)Starting frontend development server...$(NC)"
	cd frontend && npm start

frontend-test: ## Run frontend tests
	@echo "$(BLUE)Running frontend tests...$(NC)"
	cd frontend && npm test

# Cleanup
clean: ## Clean temporary files and caches
	@echo "$(BLUE)Cleaning temporary files...$(NC)"
	find . -type d -name "__pycache__" -delete
	find . -type f -name "*.pyc" -delete
	find . -type f -name "*.pyo" -delete
	find . -type f -name ".coverage" -delete
	find . -type d -name "*.egg-info" -exec rm -rf {} + 2>/dev/null || true
	rm -rf build/
	rm -rf dist/
	rm -rf htmlcov/
	rm -rf .pytest_cache/
	rm -rf logs/*.log
	@echo "$(GREEN)Cleanup complete!$(NC)"

clean-all: clean docker-clean ## Clean everything including Docker
	@echo "$(GREEN)Complete cleanup finished!$(NC)"

# Security
security-check: ## Run security checks
	@echo "$(BLUE)Running security checks...$(NC)"
	pip install safety bandit
	safety check
	bandit -r . -f json -o security-report.json || true
	@echo "$(GREEN)Security check complete! Check security-report.json$(NC)"

# Performance
benchmark: ## Run performance benchmarks
	@echo "$(BLUE)Running performance benchmarks...$(NC)"
	python -m pytest tests/ -m "slow" --benchmark-only
	@echo "$(GREEN)Benchmarks complete!$(NC)"

load-test: ## Run load testing (requires running server)
	@echo "$(BLUE)Running load tests...$(NC)"
	@echo "$(YELLOW)Make sure the server is running first with 'make run'$(NC)"
	python -c "import asyncio, aiohttp, time; \
	async def test(): \
		async with aiohttp.ClientSession() as session: \
			tasks = [session.get('http://localhost:8000/') for _ in range(100)]; \
			start = time.time(); \
			responses = await asyncio.gather(*tasks); \
			end = time.time(); \
			print(f'100 requests completed in {end-start:.2f}s'); \
			print(f'Average response time: {(end-start)/100*1000:.2f}ms'); \
	asyncio.run(test())"

# Deployment
deploy-check: ## Check deployment readiness
	@echo "$(BLUE)Checking deployment readiness...$(NC)"
	@echo "$(YELLOW)Environment variables:$(NC)"
	@make check-env
	@echo "$(YELLOW)Code quality:$(NC)"
	@make format-check
	@make lint
	@echo "$(YELLOW)Tests:$(NC)"
	@make test
	@echo "$(GREEN)Deployment checks complete!$(NC)"

# Documentation
docs: ## Generate documentation
	@echo "$(BLUE)Generating documentation...$(NC)"
	@echo "API documentation available at: http://localhost:8000/docs"
	@echo "ReDoc documentation available at: http://localhost:8000/redoc"

# Monitoring
logs: ## View application logs
	@echo "$(BLUE)Viewing application logs...$(NC)"
	tail -f logs/doctalk_ai.log 2>/dev/null || echo "No log file found. Run the application first."

status: ## Check service status
	@echo "$(BLUE)Checking service status...$(NC)"
	@curl -s http://localhost:8000/ > /dev/null && echo "$(GREEN)✓ Backend is running$(NC)" || echo "$(RED)✗ Backend is not running$(NC)"
	@curl -s http://localhost:3000/ > /dev/null && echo "$(GREEN)✓ Frontend is running$(NC)" || echo "$(YELLOW)○ Frontend is not running$(NC)"
	@mongosh --eval "db.adminCommand('ping')" > /dev/null 2>&1 && echo "$(GREEN)✓ MongoDB is running$(NC)" || echo "$(RED)✗ MongoDB is not running$(NC)"

# Quick Setup
setup: setup-env install db-setup ## Quick setup for new development environment
	@echo "$(GREEN)Setup complete! Next steps:$(NC)"
	@echo "1. Edit .env file with your API keys"
	@echo "2. Run 'make run' to start the server"
	@echo "3. Visit http://localhost:8000/demo to test"

setup-full: setup frontend-install docker-build ## Complete setup including frontend and Docker
	@echo "$(GREEN)Full setup complete!$(NC)"
	@echo "$(YELLOW)Available commands:$(NC)"
	@echo "- make run          # Start backend only"
	@echo "- make frontend-dev # Start frontend only"
	@echo "- make docker-run   # Start everything with Docker"

# CI/CD Helpers
ci-install: ## Install dependencies for CI
	@echo "$(BLUE)Installing CI dependencies...$(NC)"
	pip install -r requirements.txt
	pip install pytest pytest-cov pytest-asyncio black flake8 isort

ci-test: ## Run tests for CI
	@echo "$(BLUE)Running CI tests...$(NC)"
	make format-check
	make lint
	make test-coverage

# Version Management
version: ## Show current version
	@echo "$(BLUE)DocTalk AI Version Information:$(NC)"
	@python -c "import sys; print(f'Python: {sys.version}')"
	@pip show doctalk-ai 2>/dev/null | grep Version || echo "Version: Development"

# Help for specific topics
help-api: ## Show API endpoints help
	@echo "$(CYAN)DocTalk AI API Endpoints:$(NC)"
	@echo "$(GREEN)GET  /$(NC)                    - Health check"
	@echo "$(GREEN)GET  /appointments$(NC)        - List appointments"
	@echo "$(GREEN)POST /appointments$(NC)        - Create appointment"
	@echo "$(GREEN)GET  /demo$(NC)                - Built-in demo page"
	@echo "$(GREEN)GET  /docs$(NC)                - Interactive API docs"
	@echo "$(GREEN)WS   /ws/voice$(NC)            - Voice interaction WebSocket"

help-docker: ## Show Docker commands help
	@echo "$(CYAN)Docker Commands:$(NC)"
	@echo "$(GREEN)make docker-build$(NC)     - Build all containers"
	@echo "$(GREEN)make docker-run$(NC)       - Start all services"
	@echo "$(GREEN)make docker-stop$(NC)      - Stop all services"
	@echo "$(GREEN)make docker-logs$(NC)      - View service logs"
	@echo "$(GREEN)make docker-clean$(NC)     - Clean up containers and volumes"

help-env: ## Show environment setup help
	@echo "$(CYAN)Environment Setup:$(NC)"
	@echo "$(YELLOW)Required API Keys:$(NC)"
	@echo "- DEEPGRAM_API_KEY: Get from https://deepgram.com"
	@echo "- GEMINI_API_KEY: Get from https://makersuite.google.com/app/apikey"  
	@echo "- ELEVENLABS_API_KEY: Get from https://elevenlabs.io"
	@echo ""
	@echo "$(YELLOW)Optional Settings:$(NC)"
	@echo "- MONGODB_URL: Database connection (default: mongodb://localhost:27017)"
	@echo "- PORT: Server port (default: 8000)"
	@echo "- DEBUG: Enable debug mode (default: false)"