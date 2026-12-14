import uuid
import calendar
from datetime import date

from decimal import Decimal, ROUND_DOWN

from dateutil.relativedelta import relativedelta
from django.db import transaction, IntegrityError

from django.db.models import Sum, Q

from django.utils import timezone

from .models import Expense, RecurringExpense


def create_expense(user, title, amount, date, category):
    expense = Expense.objects.create(
        user=user,
        title=title,
        amount=amount,
        date=date,
        category=category
    )

    return expense


@transaction.atomic
def create_recurring_expense(user, title, amount, date, category):

    if amount <= 0:
        raise ValueError(
            'O valor da despesa deve ser maior que zero.'
        )

    # 1. Cria a regra de recorrência
    recurring_expense = RecurringExpense.objects.create(
        user=user,
        title=title,
        amount=amount,
        category=category,
        day_of_month=date.day,
        start_date=date
    )

    # 2. Cria a primeira ocorrência
    expense = Expense.objects.create(
        user=user,
        title=title,
        amount=amount,
        date=date,
        category=category,
        recurring_expense=recurring_expense
    )

    return recurring_expense, expense


def get_recurring_occurrence_date(recurring_expense, year, month):

    last_day = calendar.monthrange(year, month)[1]

    day = min(recurring_expense.day_of_month, last_day)

    return date(year, month, day)


@transaction.atomic
def create_recurring_occurrence(recurring_expense, year, month):

    if not recurring_expense.is_active:
        raise ValueError(
            'Esta recorrência está inativa.'
        )

    occurrence_date = get_recurring_occurrence_date(
        recurring_expense,
        year,
        month
    )

    if occurrence_date < recurring_expense.start_date:
        return None

    existing_expense = Expense.objects.filter(
        recurring_expense=recurring_expense,
        date=occurrence_date
    ).first()

    if existing_expense:
        return existing_expense

    try:
        with transaction.atomic():
            expense = Expense.objects.create(
                user=recurring_expense.user,
                title=recurring_expense.title,
                amount=recurring_expense.amount,
                date=occurrence_date,
                category=recurring_expense.category,
                recurring_expense=recurring_expense
            )

            return expense

    except IntegrityError:
        return Expense.objects.get(
            recurring_expense=recurring_expense,
            date=occurrence_date
        )


@transaction.atomic
def generate_monthly_recurring_expenses(year, month):

    recurring_expenses = RecurringExpense.objects.filter(
        is_active=True
    )

    created_expenses = []

    for recurring_expense in recurring_expenses:

        occurrence_date = get_recurring_occurrence_date(
            recurring_expense,
            year,
            month
        )

        if occurrence_date < recurring_expense.start_date:
            continue

        existing_expense = Expense.objects.filter(
            recurring_expense=recurring_expense,
            date=occurrence_date
        ).exists()

        if existing_expense:
            continue

        expense = create_recurring_occurrence(
            recurring_expense=recurring_expense,
            year=year,
            month=month
        )

        if expense is not None:
            created_expenses.append(expense)

    return created_expenses


@transaction.atomic
def create_installment_expenses(user, title, amount, date, category, installments, installment_amount=None):
    if installments < 2 or installments > 48:
        raise ValueError(
            'O número de parcelas deve estar entre 2 e 48.'
        )

    if amount <= 0:
        raise ValueError(
            'O valor da despesa deve ser maior que zero.'
        )

    if installment_amount is not None and installment_amount <= 0:
        raise ValueError(
            'O valor da parcela deve ser maior que zero.'
        )

    installment_group = uuid.uuid4()

    has_custom_installment_amount = installment_amount is not None

    if installment_amount is None:
        installment_amount = (
                amount / Decimal(installments)
        ).quantize(Decimal('0.01'), rounding=ROUND_DOWN)

    expenses = []

    for installment_number in range(1, installments + 1):
        installment_date = date + relativedelta(
            months=installment_number - 1
        )

        current_amount = installment_amount

        if (
                not has_custom_installment_amount
                and installment_number == installments
        ):
            current_amount = amount - (
                    installment_amount * Decimal(installments - 1)
            )

        expense = Expense(
            user=user,
            title=title,
            amount=current_amount,
            date=installment_date,
            category=category,
            installment_number=installment_number,
            total_installments=installments,
            installment_group=installment_group
        )

        expenses.append(expense)

    Expense.objects.bulk_create(expenses)

    return expenses


@transaction.atomic
def create_expenses_batch(user, expenses_data):
    created_expenses = []

    for expense_data in expenses_data:
        installments = expense_data.get('installments')

        if installments:
            expenses = create_installment_expenses(
                user=user,
                title=expense_data['title'],
                amount=expense_data['amount'],
                date=expense_data['date'],
                category=expense_data['category'],
                installments=installments,
                installment_amount=expense_data.get('installment_amount')
            )

            created_expenses.extend(expenses)

        else:
            expense = create_expense(
                user=user,
                title=expense_data['title'],
                amount=expense_data['amount'],
                date=expense_data['date'],
                category=expense_data['category']
            )

            created_expenses.append(expense)

    return created_expenses


def get_installment_summary(expense):
    """
    Retorna informações financeiras sobre uma compra parcelada.

    total_amount:
        Soma de todas as parcelas da compra.

    remaining_amount:
        Soma de todas as parcelas ainda não pagas.
    """

    installments = Expense.objects.filter(
        user=expense.user,
        installment_group=expense.installment_group
    )

    total_amount = installments.aggregate(
        total=Sum('amount')
    )['total'] or Decimal('0.00')

    remaining_amount = installments.filter(
        is_paid=False
    ).aggregate(
        total=Sum('amount')
    )['total'] or Decimal('0.00')

    return {
        'expense': expense,
        'total_amount': total_amount,
        'remaining_amount': remaining_amount,
    }


@transaction.atomic
def delete_expense(expense):

    if expense.recurring_expense_id is not None:

        recurring_expense = expense.recurring_expense

        if recurring_expense.is_active:
            # Primeira exclusão: cancela a recorrência
            recurring_expense.is_active = False
            recurring_expense.save(update_fields=['is_active'])

        else:
            # Segunda exclusão: remove somente esta ocorrência
            expense.delete()

    elif expense.installment_group is not None:
        Expense.objects.filter(
            user=expense.user,
            installment_group=expense.installment_group
        ).delete()

    else:
        expense.delete()


@transaction.atomic
def update_expense(
    expense,
    title,
    amount,
    date,
    category,
    is_installment,
    installments=None,
    installment_amount=None,
    is_recurring=False
):
    was_installment = expense.installment_group is not None
    was_recurring = expense.recurring_expense_id is not None

    user = expense.user

    # Impede conversões entre despesas parceladas e recorrentes.
    if was_installment and is_recurring:
        raise ValueError(
            'Não é possível converter uma despesa parcelada em recorrente.'
        )

    if was_recurring and is_installment:
        raise ValueError(
            'Não é possível converter uma despesa recorrente em parcelada.'
        )

    # 1. Recorrente -> Recorrente
    if was_recurring and is_recurring:
        recurring_expense = expense.recurring_expense

        # Evita conflito com outra ocorrência da mesma regra.
        date_already_exists = Expense.objects.filter(
            recurring_expense=recurring_expense,
            date=date
        ).exclude(
            pk=expense.pk
        ).exists()

        if date_already_exists:
            raise ValueError(
                'Já existe uma ocorrência desta recorrência '
                'na data informada.'
            )

        # Atualiza a ocorrência selecionada.
        expense.title = title
        expense.amount = amount
        expense.date = date
        expense.category = category

        expense.save(
            update_fields=[
                'title',
                'amount',
                'date',
                'category'
            ]
        )

        # Atualiza a regra para as próximas ocorrências.
        recurring_expense.title = title
        recurring_expense.amount = amount
        recurring_expense.category = category
        recurring_expense.day_of_month = date.day
        recurring_expense.is_active = True

        recurring_expense.save(
            update_fields=[
                'title',
                'amount',
                'category',
                'day_of_month',
                'is_active'
            ]
        )

        return expense

    # 2. Recorrente -> Simples
    if was_recurring and not is_recurring:
        recurring_expense = expense.recurring_expense

        # Desativa a regra de recorrência.
        recurring_expense.is_active = False
        recurring_expense.save(update_fields=['is_active'])

        # Desvincula somente a ocorrência selecionada.
        expense.recurring_expense = None
        expense.save(update_fields=['recurring_expense'])

        expense.title = title
        expense.amount = amount
        expense.date = date
        expense.category = category
        expense.save()

        return expense

    # 3. Simples -> Recorrente
    if not was_recurring and is_recurring:
        recurring_expense = RecurringExpense.objects.create(
            user=user,
            title=title,
            amount=amount,
            category=category,
            day_of_month=date.day,
            start_date=date
        )

        # Reaproveita o registro da despesa simples.
        expense.title = title
        expense.amount = amount
        expense.date = date
        expense.category = category
        expense.recurring_expense = recurring_expense

        expense.save()

        return expense

    # 4. Simples -> Simples
    if not was_installment and not is_installment:
        expense.title = title
        expense.amount = amount
        expense.date = date
        expense.category = category

        expense.save()

        return expense

    # 5. Simples -> Parcelada
    if not was_installment and is_installment:
        expense.delete()

        return create_installment_expenses(
            user=user,
            title=title,
            amount=amount,
            date=date,
            category=category,
            installments=installments,
            installment_amount=installment_amount
        )

    installment_group = expense.installment_group

    # 6. Parcelada -> Simples
    if was_installment and not is_installment:
        Expense.objects.filter(
            user=user,
            installment_group=installment_group
        ).delete()

        return create_expense(
            user=user,
            title=title,
            amount=amount,
            date=date,
            category=category
        )

    # 7. Parcelada -> Parcelada
    old_installments = list(
        Expense.objects.filter(
            user=user,
            installment_group=installment_group
        ).order_by('installment_number')
    )

    paid_installment_numbers = {
        item.installment_number
        for item in old_installments
        if item.is_paid
    }

    Expense.objects.filter(
        user=user,
        installment_group=installment_group
    ).delete()

    new_installments = create_installment_expenses(
        user=user,
        title=title,
        amount=amount,
        date=date,
        category=category,
        installments=installments,
        installment_amount=installment_amount
    )

    # Preserva o status das parcelas que já estavam pagas.
    for item in new_installments:
        if item.installment_number in paid_installment_numbers:
            update_payment_status(item, True)

    return new_installments


def update_payment_status(expense, is_paid):
    expense.is_paid = is_paid
    expense.save(update_fields=['is_paid'])

    return expense


def get_monthly_financial_summary(user, year, month):
    expenses = Expense.objects.filter(
        user=user,
        date__year=year,
        date__month=month
    )

    summary = expenses.aggregate(
        total_expenses=Sum('amount'),
        total_paid=Sum(
            'amount',
            filter=Q(is_paid=True)
        ),
        total_pending=Sum(
            'amount',
            filter=Q(is_paid=False)
        )
    )

    return {
        'total_expenses': summary['total_expenses'] or Decimal('0.00'),
        'total_paid': summary['total_paid'] or Decimal('0.00'),
        'total_pending': summary['total_pending'] or Decimal('0.00'),
    }


def get_monthly_expenses_by_category(user, year, month):
    expenses = (
        Expense.objects.filter(
            user=user,
            date__year=year,
            date__month=month
        )
        .values('category')
        .annotate(total=Sum('amount'))
        .order_by('-total')
    )

    category_names = dict(Expense.CATEGORY_CHOICES)

    return [
        {
            'category': category_names.get(
                item['category'],
                item['category']
            ),
            'total': float(item['total'])
        }
        for item in expenses
    ]


def get_total_pending_expenses(user):
    today = timezone.localdate()

    total = Expense.objects.filter(
        user=user,
        is_paid=False,
        date__lte=today
    ).aggregate(
        total=Sum('amount')
    )['total']

    return total or Decimal('0.00')