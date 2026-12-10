# Mapping Violence

A Django web application for documenting and analyzing patterns of early modern violence. This project powers the [Mapping Early Modern Violence](https://earlymodernviolence.org/) website, providing historians with tools to explore historical crime data from Venice and surrounding regions.

## About the Project

Mapping Violence is a collaborative research project that examines violent crime in early modern Europe, focusing on cases from Venice and the Venetian terraferma. The project digitizes and analyzes court records, witness testimonies, and archival documents to understand patterns of violence, social relationships, and legal proceedings in the 16th and 17th centuries.

**⚠️ Work in Progress**: This project is actively under development. Features and data presented here are preliminary unless they appear on the production website at [earlymodernviolence.org](https://earlymodernviolence.org/).

## Features

- **Crime Database**: Comprehensive cataloging of violent crimes with detailed metadata
- **Person Registry**: Network of individuals involved in criminal cases (victims, perpetrators, witnesses, judges)
- **Historical Date Handling**: Specialized fields for managing uncertain and approximate historical dates
- **Geographic Data**: Hierarchical location system with cities and specific locations, supporting historical place names and modern coordinates
- **Content Management**: Wagtail CMS integration for managing static content and project information
- **Data Import/Export**: CSV-based data ingestion and export capabilities
- **Advanced Search**: Multi-faceted search and filtering across crimes, people, and locations

## Technology Stack

- **Backend**: Django 5.1+ with Python 3.12
- **CMS**: Wagtail 7.1 for content administration
- **Database**: PostgreSQL 16 with PostGIS support
- **Frontend**: Django templates with hand-written CSS (no build step)
- **Authentication**: Django Allauth with social login support
- **Development**: `uv` for dependency management, Black for code formatting

## Key Models

- **Crime**: Central model storing details about violent incidents, court proceedings, and outcomes
- **Person**: Individuals involved in cases (victims, perpetrators, witnesses, court officials)
- **Event**: Ceremonial or social events connected to crimes (feast days, weddings, etc.)
- **Weapon**: Categorized inventory of weapons used in violent acts
- **City**: Towns and cities with general coordinates and administrative information
- **Location**: Specific places within cities, including category of space and detailed descriptions

## Installation

### Prerequisites

- Python 3.12+
- PostgreSQL 16+
- Node.js (for frontend dependencies)
- [uv](https://docs.astral.sh/uv/) (Python package manager)

### Setup

1. Clone the repository:
```bash
git clone git@github.com:chnm/mv-django.git
cd mapping_violence
```

2. Install Python dependencies:
```bash
uv sync
```

3. Set up environment variables:
```bash
cp .env.example .env
# Edit .env with your database credentials and other settings
```

5. Set up the database:
```bash
uv run manage.py migrate
uv run manage.py createsuperuser
```

6. Load initial data (optional):
```bash
uv run manage.py loaddata fixtures/weapon_types.json
```

7. Run the development server:
```bash
uv run manage.py runserver
```

## Deployment

Production is <https://earlymodernviolence.org> on the RRCHNM k0s cluster. A
push to `main` builds the image, pins its digest in `k8s/kustomization.yaml`,
and Argo CD deploys the `k8s/` overlay, built from the shared
[k8s-django](https://forge.rrchnm.internal/rrchnm-systems/k8s-django)
components. PostgreSQL and the uploaded media are backed up nightly, and a
sanitized copy of the database is refreshed nightly for developers.

## Development

### Code Style

This project uses Black for Python code formatting and follows Django best practices:

```bash
# Format code
uv run black .

# Run linting
uv run pylint mapping_violence/

# Format HTML templates
uv run djhtml templates/
```

### Frontend Development

CSS is hand-written with no build step: edit the files in `theme/static/css/` directly (`base.css` for tokens, reset, nav and footer; `prose.css` for long-form CMS content; `pages/*.css` for page-specific styles).

### Testing

```bash
# Run tests
uv run pytest
```

## Project Structure

```
mapping_violence/
├── config/              # Django settings and configuration
├── mapping_violence/    # Main app with Crime, Person models
├── content/            # Wagtail CMS pages and content
├── locations/          # Geographic models and utilities
├── historical_dates/   # Custom date handling for uncertain dates
├── theme/             # Frontend theme: hand-written CSS and app templates
├── templates/         # Django templates
├── static/           # Static assets
├── fixtures/         # Initial data fixtures
└── docs/            # Project documentation
```

## Data Model Overview

The application centers around documenting violent crimes with rich contextual information:

- **Crimes** are linked to **People** (victims, perpetrators, witnesses)
- **Historical dates** handle uncertainty in early modern records
- **Cities** and **Locations** provide hierarchical geographic context, allowing multiple location types within the same city
- **Events** connect crimes to social and religious occasions
- **Weapons** are categorized and defined for analysis

## Contributing

1. Fork the repository
2. Create a feature branch (`git checkout -b feat/amazing-feature`)
3. Make your changes following the code style guidelines
4. Run tests and ensure they pass
5. Commit your changes (`git commit -m 'Add amazing feature'`)
6. Push to the branch (`git push origin feat/amazing-feature`)
7. Open a Pull Request

## License

This project is licensed under the MIT License. See the [LICENSE](LICENSE) file for details.

## Acknowledgments

This project is developed by the [Roy Rosenzweig Center for History and New Media](https://rrchnm.org/) at George Mason University.

## Contact

- Project Lead: Amanda Madden
- Lead Developer: Jason Heppler (jheppler@gmu.edu)

For technical issues, please use the GitHub issue tracker.
