import os
import sys
import typer
from rich.console import Console
from rich.table import Table
from rich.panel import Panel

from user_profile.loader import load_candidate_profile
from storage.db import JobDatabase
from scraper.job_scraper import scrape_jobs_with_jobspy
from matcher.matcher import JobMatcher
from tailor.generator import TailorEngine
from applier.playwright_applier import PlaywrightApplier

app = typer.Typer(help="Job Application & Accurate Match Automation POC")
console = Console()
db = JobDatabase()


@app.command()
def auto(
    query: str = typer.Option("Software Engineer", "--query", "-q", help="Search keywords"),
    location: str = typer.Option("Bengaluru, India", "--location", "-l", help="Target location"),
    remote: bool = typer.Option(False, "--remote", "-r", help="Remote jobs only"),
    limit: int = typer.Option(5, "--limit", "-n", help="Number of jobs to query"),
    min_score: float = typer.Option(60.0, "--min-score", "-m", help="Minimum match score (0-100) to apply"),
    mock: bool = typer.Option(False, "--mock", help="Force sample mock postings"),
    review: bool = typer.Option(True, "--review/--no-review", help="Pause for review before final submission"),
    headless: bool = typer.Option(False, "--headless", help="Run browser in headless mode")
):
    """End-to-end automated workflow: Search -> Match -> Tailor -> Apply."""
    profile = load_candidate_profile()
    console.print(Panel(
        f"[bold green]Automated Job Hunt Pipeline[/bold green]\n"
        f"Candidate: [bold]{profile.personal_info.full_name}[/bold] ({profile.personal_info.email})\n"
        f"Target Query: [cyan]{query}[/cyan] | Location: [cyan]{location}[/cyan] (Remote: {remote})\n"
        f"Min Score Threshold: [yellow]{min_score}%[/yellow] | Review Mode: [cyan]{review}[/cyan]",
        title="Pipeline Initialized"
    ))

    # Step 1: Search
    console.print("\n[bold]Step 1: Scraping and indexing job postings...[/bold]")
    if mock:
        from scraper.job_scraper import generate_mock_jobs
        jobs = generate_mock_jobs(query, location, limit, remote)
    else:
        jobs = scrape_jobs_with_jobspy(query, location, limit, is_remote=remote)

    if not jobs:
        console.print("[yellow]No live postings were returned. No sample jobs will be used for applications.[/yellow]")
        return

    db.insert_jobs(jobs)
    console.print(f"[green]Indexed {len(jobs)} jobs.[/green]")

    # Step 2: Match & Score
    console.print("\n[bold]Step 2: Performing Semantic Match & Fit Analysis...[/bold]")
    matcher = JobMatcher(profile)
    tailor_engine = TailorEngine(profile)
    applier = PlaywrightApplier(profile, headless=headless, review_mode=review)

    qualified_jobs = []
    for job in jobs:
        evaluation = matcher.evaluate_job(job)
        db.save_evaluation(job["id"], evaluation)
        score = evaluation["match_score"]

        status_tag = "[green]QUALIFIED[/green]" if score >= min_score else "[red]BELOW THRESHOLD[/red]"
        console.print(f" -> {job['title']} @ {job['company']}: Match = [bold]{score:.1f}%[/bold] ({status_tag})")

        if score >= min_score and evaluation["recommendation"] in ["APPLY", "REVIEW"]:
            qualified_jobs.append((job, evaluation))

    if not qualified_jobs:
        console.print(f"[yellow]No jobs met the minimum score threshold of {min_score}%.[/yellow]")
        return

    # Step 3 & 4: Tailor & Apply
    console.print(f"\n[bold]Step 3 & 4: Tailoring and Applying to {len(qualified_jobs)} qualified jobs...[/bold]")
    for job, eval_data in qualified_jobs:
        console.print(f"\n[bold cyan]Processing application for: {job['title']} @ {job['company']}[/bold cyan]")
        cover_letter = tailor_engine.generate_cover_letter(job, eval_data)
        highlights = tailor_engine.generate_tailored_resume_highlights(job, eval_data)
        db.save_application(job["id"], "TAILORED", cover_letter, highlights)

        result = applier.apply_to_job(job, cover_letter)
        status = result.get("status", "COMPLETED")
        db.save_application(job["id"], status, cover_letter=cover_letter, notes=result.get("message", ""))
        console.print(f"Result for {job['company']}: [bold]{status}[/bold]")

    console.print("\n[bold green]Automated pipeline completed successfully![/bold green]")


@app.command()
def search(
    query: str = typer.Option("Embedded Systems Software Engineer", "--query", "-q", help="Search keywords"),
    location: str = typer.Option("San Jose, CA", "--location", "-l", help="Target location"),
    remote: bool = typer.Option(False, "--remote", "-r", help="Remote jobs only"),
    limit: int = typer.Option(5, "--limit", "-n", help="Number of jobs to query"),
    mock: bool = typer.Option(False, "--mock", help="Force sample mock postings")
):
    """Scrapes job postings from LinkedIn, Indeed, Glassdoor or sample data."""
    console.print(f"[bold green]Initiating job search for:[/bold green] '{query}' in '{location}' (Remote: {remote})...")

    if mock:
        from scraper.job_scraper import generate_mock_jobs
        jobs = generate_mock_jobs(query, location, limit, remote)
    else:
        jobs = scrape_jobs_with_jobspy(query, location, limit, is_remote=remote)

    if not jobs:
        console.print("[yellow]No new jobs found or scrapers were throttled. Use --mock to test with sample data.[/yellow]")
        return

    inserted = db.insert_jobs(jobs)
    console.print(f"[bold green]Successfully indexed {len(jobs)} jobs ({inserted} new) into database.[/bold green]")

    table = Table(title="Scraped Job Postings")
    table.add_column("Job ID", style="cyan", no_wrap=True)
    table.add_column("Title", style="white")
    table.add_column("Company", style="magenta")
    table.add_column("Location", style="blue")

    for j in jobs:
        table.add_row(j["id"], j["title"], j["company"], j["location"])

    console.print(table)
    console.print("\nRun [bold cyan]python main.py match[/bold cyan] to score jobs against your profile.")


@app.command()
def match(
    min_score: float = typer.Option(0.0, "--min-score", "-m", help="Filter by minimum score")
):
    """Evaluates and scores all scraped jobs against your candidate profile."""
    profile = load_candidate_profile()
    matcher = JobMatcher(profile)
    jobs = db.get_all_jobs()

    if not jobs:
        console.print("[yellow]No jobs in database. Run 'python main.py search' first.[/yellow]")
        return

    table = Table(title="Candidate Fit & Skill Gap Analysis")
    table.add_column("Job ID", style="cyan")
    table.add_column("Role & Company", style="white")
    table.add_column("Score", justify="right")
    table.add_column("Recommendation", style="bold")
    table.add_column("Matched Skills", style="green")
    table.add_column("Missing / Gaps", style="red")

    for job in jobs:
        evaluation = matcher.evaluate_job(job)
        db.save_evaluation(job["id"], evaluation)

        score = evaluation["match_score"]
        if score < min_score:
            continue

        rec_style = "bold green" if evaluation["recommendation"] == "APPLY" else ("bold yellow" if evaluation["recommendation"] == "REVIEW" else "bold red")
        score_style = "green" if score >= 75 else ("yellow" if score >= 55 else "red")

        table.add_row(
            job["id"],
            f"{job['title']}\n[dim]{job['company']}[/dim]",
            f"[{score_style}]{score:.1f}%[/{score_style}]",
            f"[{rec_style}]{evaluation['recommendation']}[/{rec_style}]",
            ", ".join(evaluation.get("matched_skills", [])[:3]),
            ", ".join(evaluation.get("missing_skills", [])[:3])
        )

    console.print(table)
    console.print("\nRun [bold cyan]python main.py tailor --job-id <ID>[/bold cyan] to generate custom application materials.")


@app.command()
def tailor(
    job_id: str = typer.Option(..., "--job-id", "-j", help="Target Job ID from database")
):
    """Generates tailored resume highlights and a grounded cover letter for a specific job."""
    profile = load_candidate_profile()
    job = db.get_job_by_id(job_id)
    if not job:
        console.print(f"[red]Job ID '{job_id}' not found in database.[/red]")
        return

    evaluation = db.get_evaluation(job_id)
    if not evaluation:
        matcher = JobMatcher(profile)
        evaluation = matcher.evaluate_job(job)
        db.save_evaluation(job_id, evaluation)

    tailor_engine = TailorEngine(profile)
    cover_letter = tailor_engine.generate_cover_letter(job, evaluation)
    highlights = tailor_engine.generate_tailored_resume_highlights(job, evaluation)

    db.save_application(job_id, "TAILORED", cover_letter, highlights)

    console.print(Panel(
        f"[bold cyan]Target Role:[/bold cyan] {job['title']} @ {job['company']}\n"
        f"[bold cyan]Match Score:[/bold cyan] {evaluation['match_score']}%\n\n"
        f"[bold yellow]Selected Resume Highlights:[/bold yellow]\n{highlights}\n\n"
        f"[bold green]Tailored Cover Letter:[/bold green]\n{cover_letter}",
        title=f"Application Package: {job_id}",
        expand=False
    ))
    console.print("\nRun [bold cyan]python main.py apply --job-id " + job_id + "[/bold cyan] to start browser autofill.")


@app.command()
def apply(
    job_id: str = typer.Option(..., "--job-id", "-j", help="Target Job ID"),
    review: bool = typer.Option(True, "--review/--no-review", help="Pause for manual review before submit"),
    headless: bool = typer.Option(False, "--headless", help="Run browser in background")
):
    """Fills out the job application using Playwright browser automation."""
    profile = load_candidate_profile()
    job = db.get_job_by_id(job_id)
    if not job:
        console.print(f"[red]Job ID '{job_id}' not found.[/red]")
        return

    tailor_engine = TailorEngine(profile)
    evaluation = db.get_evaluation(job_id) or {}
    cover_letter = tailor_engine.generate_cover_letter(job, evaluation)

    applier = PlaywrightApplier(profile, headless=headless, review_mode=review)
    console.print(f"[bold green]Starting application bot for {job['title']} @ {job['company']}...[/bold green]")
    result = applier.apply_to_job(job, cover_letter)

    status = result.get("status", "COMPLETED")
    db.save_application(job_id, status, cover_letter=cover_letter, notes=result.get("message", ""))
    console.print(f"[bold cyan]Application finished with status:[/bold cyan] {status}")


if __name__ == "__main__":
    app()
