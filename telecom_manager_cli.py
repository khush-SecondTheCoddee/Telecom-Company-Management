# telecom_manager_cli.py
import json
import uuid
from datetime import datetime
from typing import Dict, List, Optional
from pydantic import BaseModel, Field, validator
import typer
from rich.console import Console
from rich.table import Table

# Initialize rich console for attractive output
console = Console()
app = typer.Typer(name="Telecom Manager CLI", help="A command-line tool for managing a simulated Telecom Company.")

# --- 1. Pydantic Data Models ---

class Plan(BaseModel):
    """Defines a telecom service plan."""
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    name: str
    monthly_fee: float = Field(ge=0)
    data_limit_gb: float = Field(ge=0)
    call_limit_minutes: float = Field(ge=0)
    data_overage_rate_per_gb: float = 5.0  # $5 per GB overage
    call_overage_rate_per_min: float = 0.10 # $0.10 per minute overage

class Customer(BaseModel):
    """Defines a customer with an assigned plan."""
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    name: str
    address: str
    phone: str
    plan_id: str
    is_active: bool = True
    joined_date: str = Field(default_factory=lambda: datetime.now().strftime("%Y-%m-%d"))

class UsageRecord(BaseModel):
    """Simulates a Call Detail Record (CDR) for billing."""
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    customer_id: str
    date: str
    data_used_gb: float = Field(ge=0)
    call_duration_minutes: float = Field(ge=0)

    @validator('date')
    def validate_date_format(cls, v):
        try:
            datetime.strptime(v, "%Y-%m-%d")
        except ValueError:
            raise ValueError("Date must be in YYYY-MM-DD format.")
        return v

class Invoice(BaseModel):
    """Represents a generated bill for a customer."""
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    customer_id: str
    period_start: str
    period_end: str
    plan_charge: float
    data_overage_charge: float = 0.0
    call_overage_charge: float = 0.0
    total_amount: float
    is_paid: bool = False
    generated_date: str = Field(default_factory=lambda: datetime.now().strftime("%Y-%m-%d"))

# --- 2. Core Telecom Manager ---

DATA_FILE = "telecom_data.json"

class TelecomManager:
    """Manages all data and business logic for the telecom company."""
    
    def __init__(self):
        self.plans: Dict[str, Plan] = {}
        self.customers: Dict[str, Customer] = {}
        self.usage_records: List[UsageRecord] = []
        self.invoices: Dict[str, Invoice] = {}
        self._load_data()

    def _load_data(self):
        """Loads data from the JSON file."""
        try:
            with open(DATA_FILE, 'r') as f:
                data = json.load(f)
                self.plans = {k: Plan.parse_obj(v) for k, v in data.get("plans", {}).items()}
                self.customers = {k: Customer.parse_obj(v) for k, v in data.get("customers", {}).items()}
                self.usage_records = [UsageRecord.parse_obj(v) for v in data.get("usage_records", [])]
                self.invoices = {k: Invoice.parse_obj(v) for k, v in data.get("invoices", {}).items()}
            console.print(f"[green]Data loaded successfully from {DATA_FILE}[/green]")
        except FileNotFoundError:
            console.print(f"[yellow]No existing data file ({DATA_FILE}) found. Starting fresh.[/yellow]")
        except json.JSONDecodeError:
            console.print("[bold red]Error loading data: Invalid JSON format. Starting fresh.[/bold red]")
        except Exception as e:
            console.print(f"[bold red]An unexpected error occurred during data loading: {e}[/bold red]")

    def _save_data(self):
        """Saves current data state to the JSON file."""
        data = {
            "plans": {k: v.dict() for k, v in self.plans.items()},
            "customers": {k: v.dict() for k, v in self.customers.items()},
            # Convert list of UsageRecord objects to list of dicts
            "usage_records": [r.dict() for r in self.usage_records], 
            "invoices": {k: v.dict() for k, v in self.invoices.items()},
        }
        with open(DATA_FILE, 'w') as f:
            json.dump(data, f, indent=4)
        console.print(f"[green]Data saved to {DATA_FILE}[/green]")

    # --- Plan Management ---

    def add_plan(self, plan: Plan):
        """Adds a new service plan."""
        self.plans[plan.id] = plan
        self._save_data()
        console.print(f"[bold blue]Plan '{plan.name}' added with ID: {plan.id}[/bold blue]")

    # --- Customer Management ---

    def add_customer(self, customer: Customer):
        """Adds a new customer."""
        if customer.plan_id not in self.plans:
            console.print(f"[bold red]Error: Plan ID '{customer.plan_id}' not found. Please add the plan first.[/bold red]")
            return
        self.customers[customer.id] = customer
        self._save_data()
        console.print(f"[bold magenta]Customer '{customer.name}' added with ID: {customer.id}[/bold magenta]")

    # --- Usage Simulation ---

    def simulate_usage(self, customer_id: str, date: str, data_gb: float, call_min: float):
        """Records simulated usage for a customer."""
        if customer_id not in self.customers:
            console.print(f"[bold red]Error: Customer ID '{customer_id}' not found.[/bold red]")
            return
        
        try:
            usage = UsageRecord(
                customer_id=customer_id,
                date=date,
                data_used_gb=data_gb,
                call_duration_minutes=call_min
            )
            self.usage_records.append(usage)
            self._save_data()
            console.print(f"[cyan]Usage recorded for Customer {self.customers[customer_id].name} on {date}.[/cyan]")
        except Exception as e:
             console.print(f"[bold red]Error creating usage record: {e}[/bold red]")


    # --- Billing and Invoice Generation ---

    def generate_invoice(self, customer_id: str, period_start: str, period_end: str):
        """Generates an invoice for a specific customer and period."""
        if customer_id not in self.customers:
            console.print(f"[bold red]Error: Customer ID '{customer_id}' not found.[/bold red]")
            return
        
        customer = self.customers[customer_id]
        plan = self.plans.get(customer.plan_id)
        
        if not plan:
            console.print(f"[bold red]Error: Plan ID '{customer.plan_id}' for customer not found.[/bold red]")
            return

        try:
            start_dt = datetime.strptime(period_start, "%Y-%m-%d")
            end_dt = datetime.strptime(period_end, "%Y-%m-%d")
        except ValueError:
            console.print("[bold red]Error: Dates must be in YYYY-MM-DD format.[/bold red]")
            return
        
        # 1. Sum up usage for the period
        total_data_gb = 0.0
        total_calls_min = 0.0
        
        for record in self.usage_records:
            record_dt = datetime.strptime(record.date, "%Y-%m-%d")
            if record.customer_id == customer_id and start_dt <= record_dt <= end_dt:
                total_data_gb += record.data_used_gb
                total_calls_min += record.call_duration_minutes
        
        # 2. Calculate overage charges
        data_overage = max(0.0, total_data_gb - plan.data_limit_gb)
        call_overage = max(0.0, total_calls_min - plan.call_limit_minutes)
        
        data_charge = round(data_overage * plan.data_overage_rate_per_gb, 2)
        call_charge = round(call_overage * plan.call_overage_rate_per_min, 2)
        
        total_amount = round(plan.monthly_fee + data_charge + call_charge, 2)

        # 3. Create Invoice
        invoice = Invoice(
            customer_id=customer_id,
            period_start=period_start,
            period_end=period_end,
            plan_charge=plan.monthly_fee,
            data_overage_charge=data_charge,
            call_overage_charge=call_charge,
            total_amount=total_amount
        )

        self.invoices[invoice.id] = invoice
        self._save_data()
        
        console.print("\n" + "="*50, style="bold yellow")
        console.print(f"   INVOICE GENERATED (ID: {invoice.id[:8]}...)", style="bold yellow")
        console.print(f"   Customer: {customer.name}", style="bold yellow")
        console.print(f"   Period: {period_start} to {period_end}", style="bold yellow")
        console.print("-" * 50)
        console.print(f"   Base Plan ({plan.name}): ${plan.monthly_fee:.2f}")
        console.print(f"   Data Used: {total_data_gb:.2f} GB (Limit: {plan.data_limit_gb:.2f} GB)")
        console.print(f"   Data Overage Charge: ${data_charge:.2f}")
        console.print(f"   Calls Used: {total_calls_min:.2f} min (Limit: {plan.call_limit_minutes:.2f} min)")
        console.print(f"   Call Overage Charge: ${call_charge:.2f}")
        console.print("-" * 50)
        console.print(f"   TOTAL DUE: ${total_amount:.2f}", style="bold underline green")
        console.print("="*50, style="bold yellow")

    def mark_invoice_paid(self, invoice_id: str):
        """Marks an invoice as paid."""
        invoice = self.invoices.get(invoice_id)
        if not invoice:
            console.print(f"[bold red]Error: Invoice ID '{invoice_id}' not found.[/bold red]")
            return
        
        if invoice.is_paid:
            console.print(f"[yellow]Invoice {invoice_id[:8]}... is already marked as paid.[/yellow]")
            return

        invoice.is_paid = True
        self._save_data()
        console.print(f"[bold green]Invoice {invoice_id[:8]}... for Customer {self.customers[invoice.customer_id].name} marked as PAID.[/bold green]")


# Initialize the Manager
manager = TelecomManager()


# --- 3. Typer CLI Commands ---

@app.command(name="add-plan", help="Creates a new service plan.")
def cli_add_plan(
    name: str = typer.Argument(..., help="Name of the plan (e.g., 'Basic Data')."),
    fee: float = typer.Option(50.0, "--fee", help="Monthly fee."),
    data_limit: float = typer.Option(20.0, "--data-limit", help="Data limit in GB."),
    call_limit: float = typer.Option(300.0, "--call-limit", help="Call minutes limit."),
):
    try:
        new_plan = Plan(
            name=name,
            monthly_fee=fee,
            data_limit_gb=data_limit,
            call_limit_minutes=call_limit
        )
        manager.add_plan(new_plan)
    except Exception as e:
        console.print(f"[bold red]Validation Error: {e}[/bold red]")

@app.command(name="add-customer", help="Registers a new customer.")
def cli_add_customer(
    name: str = typer.Argument(..., help="Customer's full name."),
    phone: str = typer.Argument(..., help="Customer's phone number."),
    address: str = typer.Option(..., "--address", help="Customer's physical address."),
    plan_id: str = typer.Option(..., "--plan-id", help="The ID of the plan to assign."),
):
    try:
        new_customer = Customer(
            name=name,
            phone=phone,
            address=address,
            plan_id=plan_id
        )
        manager.add_customer(new_customer)
    except Exception as e:
        console.print(f"[bold red]Validation Error: {e}[/bold red]")


@app.command(name="use", help="Simulates customer usage (CDR).")
def cli_simulate_usage(
    customer_id: str = typer.Argument(..., help="ID of the customer."),
    date: str = typer.Option(datetime.now().strftime("%Y-%m-%d"), "--date", help="Date of usage (YYYY-MM-DD)."),
    data_gb: float = typer.Option(0.5, "--data", help="Data used in GB."),
    call_min: float = typer.Option(15.0, "--calls", help="Call duration in minutes."),
):
    manager.simulate_usage(customer_id, date, data_gb, call_min)


@app.command(name="bill", help="Generates an invoice for a customer.")
def cli_generate_invoice(
    customer_id: str = typer.Argument(..., help="ID of the customer to bill."),
    start_date: str = typer.Option("2025-10-01", "--start", help="Billing period start date (YYYY-MM-DD)."),
    end_date: str = typer.Option("2025-10-31", "--end", help="Billing period end date (YYYY-MM-DD)."),
):
    manager.generate_invoice(customer_id, start_date, end_date)

@app.command(name="pay", help="Marks an invoice as paid.")
def cli_mark_paid(
    invoice_id: str = typer.Argument(..., help="ID of the invoice to mark as paid."),
):
    manager.mark_invoice_paid(invoice_id)

# --- 4. Reporting Commands ---

@app.command(name="plans", help="Lists all available service plans.")
def cli_list_plans():
    if not manager.plans:
        console.print("[yellow]No plans defined.[/yellow]")
        return
    
    table = Table(title="Service Plans", style="bold blue")
    table.add_column("ID (Short)", style="cyan", justify="center")
    table.add_column("Name", style="bold")
    table.add_column("Fee ($)", justify="right")
    table.add_column("Data Limit (GB)", justify="right")
    table.add_column("Call Limit (min)", justify="right")

    for plan in manager.plans.values():
        table.add_row(
            f"{plan.id[:8]}...",
            plan.name,
            f"${plan.monthly_fee:.2f}",
            f"{plan.data_limit_gb:.2f}",
            f"{plan.call_limit_minutes:.2f}"
        )
    
    console.print(table)


@app.command(name="customers", help="Lists all registered customers.")
def cli_list_customers():
    if not manager.customers:
        console.print("[yellow]No customers registered.[/yellow]")
        return
    
    table = Table(title="Registered Customers", style="bold magenta")
    table.add_column("ID (Short)", style="cyan", justify="center")
    table.add_column("Name", style="bold")
    table.add_column("Phone", style="green")
    table.add_column("Plan ID (Short)", justify="center")
    table.add_column("Active", justify="center")

    for customer in manager.customers.values():
        plan_name = manager.plans.get(customer.plan_id, Plan(name="UNKNOWN", monthly_fee=0, data_limit_gb=0, call_limit_minutes=0)).name
        table.add_row(
            f"{customer.id[:8]}...",
            customer.name,
            customer.phone,
            f"{customer.plan_id[:8]}... ({plan_name})",
            "[green]Yes[/green]" if customer.is_active else "[red]No[/red]"
        )
    
    console.print(table)


@app.command(name="invoices", help="Lists all generated invoices.")
def cli_list_invoices():
    if not manager.invoices:
        console.print("[yellow]No invoices generated.[/yellow]")
        return
    
    table = Table(title="Invoices Summary", style="bold yellow")
    table.add_column("Invoice ID (Short)", style="cyan", justify="center")
    table.add_column("Customer", style="bold")
    table.add_column("Period", justify="center")
    table.add_column("Total ($)", justify="right")
    table.add_column("Status", justify="center")

    sorted_invoices = sorted(manager.invoices.values(), key=lambda i: i.generated_date, reverse=True)

    for invoice in sorted_invoices:
        customer_name = manager.customers.get(invoice.customer_id, Customer(name="UNKNOWN", address="", phone="", plan_id="")).name
        status = "[green]PAID[/green]" if invoice.is_paid else "[red]UNPAID[/red]"
        
        table.add_row(
            f"{invoice.id[:8]}...",
            customer_name,
            f"{invoice.period_start} to {invoice.period_end}",
            f"${invoice.total_amount:.2f}",
            status
        )
    
    console.print(table)

@app.callback()
def main_callback():
    """
    Telecom Manager CLI - Manage your company operations.
    Use 'telecom_manager_cli.py --help' for command list.
    """
    pass

if __name__ == "__main__":
    app()

