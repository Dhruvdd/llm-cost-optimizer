# Contributing to LLM Cost Optimizer

Thank you for your interest in contributing! 🎉

## How to Contribute

### Reporting Bugs

Found a bug? Please open an issue with:
- Clear description of the problem
- Steps to reproduce
- Expected vs actual behavior
- Your environment (OS, Python version, etc.)

### Suggesting Features

Have an idea? Open an issue with:
- Use case description
- Why this would be valuable
- Proposed implementation (if you have one)

### Code Contributions

1. **Fork the repository**

2. **Clone your fork**
   ```bash
   git clone https://github.com/YOUR-USERNAME/llm-cost-optimizer.git
   cd llm-cost-optimizer
   ```

3. **Create a branch**
   ```bash
   git checkout -b feature/your-feature-name
   ```

4. **Install dependencies**
   ```bash
   poetry install
   ```

5. **Make your changes**
   - Write clear, readable code
   - Add tests for new features
   - Update documentation
   - Follow the existing code style

6. **Run tests**
   ```bash
   pytest
   ```

7. **Commit your changes**
   ```bash
   git commit -m "Add: your feature description"
   ```

   Commit message format:
   - `Add:` for new features
   - `Fix:` for bug fixes
   - `Update:` for updates to existing features
   - `Docs:` for documentation changes
   - `Refactor:` for code refactoring

8. **Push to your fork**
   ```bash
   git push origin feature/your-feature-name
   ```

9. **Open a Pull Request**
   - Describe what you changed and why
   - Reference any related issues
   - Add screenshots/videos if relevant

## Development Setup

### Prerequisites
- Python 3.9+
- Poetry
- Docker (optional)

### Local Development

```bash
# Install dependencies
poetry install

# Start the API
cd api
poetry run uvicorn app.main:app --reload

# In another terminal, test the SDK
cd examples
poetry run python basic_usage.py
```

### Running Tests

```bash
# All tests
pytest

# With coverage
pytest --cov=llm_cost_optimizer

# Specific test file
pytest tests/test_tracker.py
```

### Code Style

We use:
- **Black** for code formatting
- **isort** for import sorting
- **Flake8** for linting
- **mypy** for type checking

Run formatters:
```bash
black .
isort .
flake8 .
mypy sdk/
```

## Project Structure

```
llm-cost-optimizer/
├── sdk/                    # Python SDK
│   └── llm_cost_optimizer/
│       ├── providers/      # Provider implementations
│       ├── utils/          # Utilities
│       └── tracker.py      # Main tracker class
├── api/                    # FastAPI backend
│   ├── app/               # App setup
│   ├── models/            # Database models
│   └── routes/            # API routes
├── examples/              # Usage examples
├── tests/                 # Test suite
├── docs/                  # Documentation
└── dashboard/             # React dashboard (future)
```

## Adding a New Provider

To add support for a new LLM provider:

1. Create `sdk/llm_cost_optimizer/providers/your_provider.py`
2. Implement the provider class (see `openai_provider.py` as example)
3. Add pricing to `sdk/llm_cost_optimizer/utils/pricing.py`
4. Update `sdk/llm_cost_optimizer/tracker.py` to detect the provider
5. Add tests in `tests/providers/test_your_provider.py`
6. Update README.md with supported providers

## Adding a New Feature

1. Discuss in an issue first (for large features)
2. Write tests first (TDD approach)
3. Implement the feature
4. Update documentation
5. Add example usage

## Questions?

- Open an issue for discussion
- Check existing issues/PRs
- Read the documentation

## Code of Conduct

Be respectful, constructive, and inclusive. We're all here to build something useful together.

---

**Thank you for contributing!** 🙏
