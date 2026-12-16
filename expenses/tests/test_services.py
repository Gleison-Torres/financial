from unittest.mock import patch, Mock
from django.db import IntegrityError

from datetime import date, timedelta
from decimal import Decimal

from django.contrib.auth.models import User
from django.contrib.auth import get_user_model

from django.test import TestCase
from django.utils import timezone

from expenses.models import Expense, RecurringExpense

from expenses.services import (
    create_expense,
    create_installment_expenses,
    create_expenses_batch,
    get_installment_summary,
    delete_expense,
    update_expense,
    update_payment_status,
    get_monthly_financial_summary,
    get_monthly_expenses_by_category,
    create_recurring_occurrence,
    get_total_pending_expenses,
    create_recurring_expense,
    get_recurring_occurrence_date,
    generate_monthly_recurring_expenses,
)


class ExpenseServiceTest(TestCase):

    def setUp(self):
        self.user = User.objects.create_user(
            username='gleison',
            password='Teste123!'
        )

    def test_create_expense(self):
        expense = create_expense(
            user=self.user,
            title='Mercado',
            amount=Decimal('600.00'),
            date=date(2026, 9, 16),
            category='alimentacao'
        )

        self.assertEqual(Expense.objects.count(), 1)

        self.assertEqual(expense.user, self.user)
        self.assertEqual(expense.title, 'Mercado')
        self.assertEqual(expense.amount, Decimal('600.00'))
        self.assertEqual(expense.date, date(2026, 9, 16))
        self.assertEqual(expense.category, 'alimentacao')

        self.assertIsNone(expense.installment_number)
        self.assertIsNone(expense.total_installments)
        self.assertIsNone(expense.installment_group)

    def test_create_installment_expenses_without_interest(self):
        expenses = create_installment_expenses(
            user=self.user,
            title='TV 4K LG',
            amount=Decimal('3000.55'),
            date=date(2026, 9, 16),
            category='compras',
            installments=10
        )

        self.assertEqual(len(expenses), 10)
        self.assertEqual(Expense.objects.count(), 10)

        self.assertEqual(expenses[0].installment_number, 1)
        self.assertEqual(expenses[9].installment_number, 10)

        self.assertEqual(expenses[0].total_installments, 10)
        self.assertEqual(expenses[9].total_installments, 10)

        self.assertEqual(expenses[0].date, date(2026, 9, 16))

        self.assertEqual(expenses[1].date, date(2026, 10, 16))

        self.assertEqual(expenses[9].date, date(2027, 6, 16))

        group = expenses[0].installment_group

        self.assertIsNotNone(group)

        for expense in expenses:
            self.assertEqual(
                expense.installment_group,
                group
            )

        self.assertEqual(expenses[0].amount, Decimal('300.05'))

        self.assertEqual(expenses[9].amount, Decimal('300.10'))

        total = sum(
            expense.amount
            for expense in expenses
        )

        self.assertEqual(total, Decimal('3000.55'))

    def test_create_installment_expenses_with_interest(self):
        expenses = create_installment_expenses(
            user=self.user,
            title='TV 4K LG',
            amount=Decimal('3000.55'),
            date=date(2026, 9, 16),
            category='compras',
            installments=10,
            installment_amount=Decimal('350.00')
        )

        self.assertEqual(len(expenses), 10)
        self.assertEqual(Expense.objects.count(), 10)

        for expense in expenses:
            self.assertEqual(
                expense.amount,
                Decimal('350.00')
            )

        total = sum(
            expense.amount
            for expense in expenses
        )

        self.assertEqual(total, Decimal('3500.00'))

    def test_invalid_installments(self):
        for installments in [0, 1, 49]:
            with self.subTest(installments=installments):
                with self.assertRaises(ValueError):
                    create_installment_expenses(
                        user=self.user,
                        title='TV',
                        amount=Decimal('3000.00'),
                        date=date(2026, 9, 16),
                        category='compras',
                        installments=installments
                    )

        self.assertEqual(Expense.objects.count(), 0)

    def test_invalid_amount(self):
        with self.assertRaises(ValueError):
            create_installment_expenses(
                user=self.user,
                title='TV',
                amount=Decimal('-100.00'),
                date=date(2026, 9, 16),
                category='compras',
                installments=10
            )

        self.assertEqual(Expense.objects.count(), 0)

    def test_invalid_installment_amount(self):
        with self.assertRaises(ValueError):
            create_installment_expenses(
                user=self.user,
                title='TV',
                amount=Decimal('3000.00'),
                date=date(2026, 9, 16),
                category='compras',
                installments=10,
                installment_amount=Decimal('-50.00')
            )

        self.assertEqual(Expense.objects.count(), 0)

    def test_installment_dates_at_end_of_month(self):
        expenses = create_installment_expenses(
            user=self.user,
            title='Notebook',
            amount=Decimal('3000.00'),
            date=date(2026, 1, 31),
            category='compras',
            installments=3
        )

        self.assertEqual(expenses[0].date, date(2026, 1, 31))
        self.assertEqual(expenses[1].date, date(2026, 2, 28))
        self.assertEqual(expenses[2].date, date(2026, 3, 31))

    def test_get_installment_summary_first_installment(self):
        expenses = create_installment_expenses(
            user=self.user,
            title='Mesa',
            amount=Decimal('500.00'),
            date=date(2026, 8, 10),
            category='compras',
            installments=5
        )

        summary = get_installment_summary(expenses[0])

        self.assertEqual(summary['expense'], expenses[0])
        self.assertEqual(summary['total_amount'], Decimal('500.00'))
        self.assertEqual(summary['remaining_amount'], Decimal('500.00'))

    def test_get_installment_summary_middle_installment(self):
        expenses = create_installment_expenses(
            user=self.user,
            title='Mesa',
            amount=Decimal('500.00'),
            date=date(2026, 8, 10),
            category='compras',
            installments=5
        )

        summary = get_installment_summary(expenses[1])

        self.assertEqual(summary['expense'].installment_number, 2)
        self.assertEqual(summary['total_amount'], Decimal('500.00'))
        self.assertEqual(summary['remaining_amount'], Decimal('500.00'))

    def test_get_installment_summary_last_installment(self):
        expenses = create_installment_expenses(
            user=self.user,
            title='Mesa',
            amount=Decimal('500.00'),
            date=date(2026, 8, 10),
            category='compras',
            installments=5
        )

        summary = get_installment_summary(expenses[4])

        self.assertEqual(summary['expense'].installment_number, 5)
        self.assertEqual(summary['total_amount'], Decimal('500.00'))
        self.assertEqual(summary['remaining_amount'], Decimal('500.00'))

    def test_get_installment_summary_respects_installment_rounding(self):
        expenses = create_installment_expenses(
            user=self.user,
            title='TV 4K LG',
            amount=Decimal('3000.55'),
            date=date(2026, 9, 16),
            category='compras',
            installments=10
        )

        summary = get_installment_summary(expenses[8])

        self.assertEqual(summary['expense'].installment_number, 9)
        self.assertEqual(summary['total_amount'], Decimal('3000.55'))
        self.assertEqual(summary['remaining_amount'], Decimal('3000.55'))

    def test_get_installment_summary_with_interest(self):
        expenses = create_installment_expenses(
            user=self.user,
            title='Notebook',
            amount=Decimal('3000.00'),
            date=date(2026, 9, 16),
            category='compras',
            installments=10,
            installment_amount=Decimal('350.00')
        )

        summary = get_installment_summary(expenses[3])

        self.assertEqual(summary['expense'].installment_number, 4)
        self.assertEqual(summary['total_amount'], Decimal('3500.00'))
        self.assertEqual(summary['remaining_amount'], Decimal('3500.00'))

    def test_get_installment_summary_excludes_paid_installments(self):
        installments = create_installment_expenses(
            user=self.user,
            title='Notebook',
            amount=Decimal('900.00'),
            date=date(2026, 10, 15),
            category='compras',
            installments=3
        )

        update_payment_status(installments[1], True)

        summary = get_installment_summary(installments[2])

        self.assertEqual(summary['total_amount'], Decimal('900.00'))
        self.assertEqual(summary['remaining_amount'], Decimal('600.00'))

    def test_get_installment_summary_all_installments_paid(self):
        installments = create_installment_expenses(
            user=self.user,
            title='Notebook',
            amount=Decimal('900.00'),
            date=date(2026, 10, 15),
            category='compras',
            installments=3
        )

        for installment in installments:
            update_payment_status(installment, True)

        summary = get_installment_summary(installments[0])

        self.assertEqual(summary['total_amount'], Decimal('900.00'))
        self.assertEqual(summary['remaining_amount'], Decimal('0.00'))


class CreateExpensesBatchTest(TestCase):

    def setUp(self):
        self.user = User.objects.create_user(
            username='gleison',
            password='Teste123!'
        )

    def test_create_expenses_batch(self):
        expenses_data = [
            {
                'title': 'TV 4K LG',
                'amount': Decimal('3000.55'),
                'date': date(2026, 9, 16),
                'category': 'compras',
                'installments': 10,
            },
            {
                'title': 'Mercado parcelado',
                'amount': Decimal('3000.50'),
                'date': date(2026, 9, 16),
                'category': 'alimentacao',
                'installments': 10,
            },
            {
                'title': 'Mercado',
                'amount': Decimal('600.00'),
                'date': date(2026, 9, 16),
                'category': 'alimentacao',
            },
        ]

        created_expenses = create_expenses_batch(
            user=self.user,
            expenses_data=expenses_data
        )

        self.assertEqual(len(created_expenses), 21)

        self.assertEqual(Expense.objects.count(), 21)

        tv_expenses = Expense.objects.filter(
            title='TV 4K LG'
        )

        market_installments = Expense.objects.filter(
            title='Mercado parcelado'
        )

        market_expense = Expense.objects.get(
            title='Mercado'
        )

        self.assertEqual(
            tv_expenses.count(),
            10
        )

        self.assertEqual(
            market_installments.count(),
            10
        )

        self.assertEqual(
            market_expense.amount,
            Decimal('600.00')
        )

        self.assertIsNone(
            market_expense.installment_number
        )

        self.assertIsNone(
            market_expense.total_installments
        )

        self.assertIsNone(
            market_expense.installment_group
        )

    def test_create_expenses_batch_with_interest(self):
        expenses_data = [
            {
                'title': 'Notebook',
                'amount': Decimal('3000.00'),
                'date': date(2026, 9, 16),
                'category': 'compras',
                'installments': 10,
                'installment_amount': Decimal('350.00'),
            }
        ]

        created_expenses = create_expenses_batch(
            user=self.user,
            expenses_data=expenses_data
        )

        self.assertEqual(
            len(created_expenses),
            10
        )

        self.assertEqual(
            Expense.objects.count(),
            10
        )

        for expense in created_expenses:
            self.assertEqual(
                expense.amount,
                Decimal('350.00')
            )

        total = sum(
            expense.amount
            for expense in created_expenses
        )

        self.assertEqual(
            total,
            Decimal('3500.00')
        )

    def test_create_expenses_batch_rollback_on_error(self):
        expenses_data = [
            {
                'title': 'Mercado',
                'amount': Decimal('600.00'),
                'date': date(2026, 9, 16),
                'category': 'alimentacao',
            },
            {
                'title': 'TV inválida',
                'amount': Decimal('3000.00'),
                'date': date(2026, 9, 16),
                'category': 'compras',
                'installments': 49,
            },
        ]

        with self.assertRaises(ValueError):
            create_expenses_batch(
                user=self.user,
                expenses_data=expenses_data
            )

        self.assertEqual(
            Expense.objects.count(),
            0
        )


class DeleteExpenseServiceTest(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(username='delete_user', password='Teste123!')
        self.other_user = get_user_model().objects.create_user(username='other_delete_user', password='Teste123!')

    def make_simple(self, user=None, title='Mercado'):
        return create_expense(user=user or self.user, title=title,
                              amount=Decimal('150.00'), date=date(2026, 10, 7),
                              category='alimentacao')

    def make_installments(self, user=None, title='Notebook'):
        return create_installment_expenses(user=user or self.user, title=title,
                                           amount=Decimal('1200.00'), date=date(2026, 10, 7),
                                           category='compras', installments=3)

    def test_delete_simple_expense(self):

        expense = self.make_simple()
        delete_expense(expense)

        self.assertFalse(Expense.objects.filter(pk=expense.pk).exists())

    def test_delete_simple_preserves_other_expenses(self):

        expense = self.make_simple()
        preserved = self.make_simple(title='Padaria')
        other = self.make_simple(user=self.other_user)
        delete_expense(expense)

        self.assertCountEqual(Expense.objects.values_list('pk', flat=True), [preserved.pk, other.pk])

    def test_delete_one_installment_deletes_entire_group(self):

        installments = self.make_installments()
        group = installments[0].installment_group
        delete_expense(installments[1])

        self.assertFalse(Expense.objects.filter(installment_group=group).exists())

    def test_delete_installments_preserves_other_groups_and_users(self):

        installments = self.make_installments()
        preserved_group = self.make_installments(title='Celular')
        other_user_group = self.make_installments(user=self.other_user)
        simple = self.make_simple()
        delete_expense(installments[2])

        self.assertEqual(Expense.objects.count(), 7)
        self.assertTrue(Expense.objects.filter(pk=simple.pk).exists())
        self.assertEqual(Expense.objects.filter(installment_group=preserved_group[0].installment_group).count(), 3)
        self.assertEqual(Expense.objects.filter(installment_group=other_user_group[0].installment_group).count(), 3)

    def test_delete_recurring_expense_deactivates_recurrence(self):
        recurring = RecurringExpense.objects.create(
            user=self.user,
            title='Internet',
            amount=Decimal('120.00'),
            category='lazer',
            day_of_month=10,
            start_date=date(2026, 1, 10)
        )

        expense = Expense.objects.create(
            user=self.user,
            title='Internet',
            amount=Decimal('120.00'),
            date=date(2026, 10, 10),
            category='lazer',
            recurring_expense=recurring
        )

        delete_expense(expense)

        recurring.refresh_from_db()
        expense.refresh_from_db()

        self.assertFalse(recurring.is_active)
        self.assertTrue(
            Expense.objects.filter(pk=expense.pk).exists()
        )

    def test_delete_recurring_occurrence_after_deactivation(self):
        recurring = RecurringExpense.objects.create(
            user=self.user,
            title='Internet',
            amount=Decimal('120.00'),
            category='lazer',
            day_of_month=10,
            start_date=date(2026, 1, 10),
            is_active=False
        )

        expense = Expense.objects.create(
            user=self.user,
            title='Internet',
            amount=Decimal('120.00'),
            date=date(2026, 10, 10),
            category='lazer',
            recurring_expense=recurring
        )

        delete_expense(expense)

        self.assertFalse(
            Expense.objects.filter(pk=expense.pk).exists()
        )

        recurring.refresh_from_db()
        self.assertFalse(recurring.is_active)


class UpdateExpenseServiceTest(TestCase):
    def setUp(self):

        self.user = get_user_model().objects.create_user(username='update_user', password='Teste123!')
        self.other_user = get_user_model().objects.create_user(username='other_update_user', password='Teste123!')

    def make_simple(self, user=None, title='Mercado'):
        return create_expense(user=user or self.user, title=title,
                              amount=Decimal('150.00'), date=date(2026, 10, 7),
                              category='alimentacao')

    def make_installments(self, user=None, title='Notebook'):
        return create_installment_expenses(user=user or self.user, title=title,
                                           amount=Decimal('1200.00'), date=date(2026, 10, 7),
                                           category='compras', installments=3)

    def update(self, expense, **overrides):
        data = dict(title='Atualizada', amount=Decimal('900.00'),
                    date=date(2026, 11, 15), category='compras',
                    is_installment=False, installments=None, installment_amount=None)
        data.update(overrides)

        return update_expense(expense=expense, **data)

    def test_simple_to_simple_updates_same_record(self):
        expense = self.make_simple()
        result = self.update(expense)
        expense.refresh_from_db()

        self.assertEqual(result.pk, expense.pk)
        self.assertEqual(expense.title, 'Atualizada')
        self.assertEqual(expense.amount, Decimal('900.00'))
        self.assertEqual(expense.date, date(2026, 11, 15))
        self.assertEqual(expense.category, 'compras')
        self.assertIsNone(expense.installment_group)
        self.assertEqual(Expense.objects.count(), 1)

    def test_simple_to_installments(self):
        expense = self.make_simple()
        old_id = expense.pk
        result = self.update(expense, is_installment=True, installments=3)

        self.assertFalse(Expense.objects.filter(pk=old_id).exists())
        self.assertEqual(len(result), 3)
        self.assertEqual([item.amount for item in result], [Decimal('300.00')] * 3)
        self.assertEqual([item.installment_number for item in result], [1, 2, 3])
        self.assertEqual([item.date for item in result],
                         [date(2026, 11, 15), date(2026, 12, 15), date(2027, 1, 15)])
        self.assertEqual(Expense.objects.count(), 3)
        self.assertEqual(len({item.installment_group for item in result}), 1)

    def test_installments_to_simple(self):

        installments = self.make_installments()
        old_group = installments[0].installment_group
        result = self.update(installments[1])

        self.assertFalse(Expense.objects.filter(installment_group=old_group).exists())
        self.assertEqual(Expense.objects.count(), 1)
        self.assertIsNone(result.installment_group)
        self.assertEqual(result.amount, Decimal('900.00'))
        self.assertEqual(result.title, 'Atualizada')

    def test_installments_to_installments_replaces_group(self):

        installments = self.make_installments()
        old_group = installments[0].installment_group
        result = self.update(installments[1], is_installment=True, installments=2)

        self.assertFalse(Expense.objects.filter(installment_group=old_group).exists())
        self.assertEqual(Expense.objects.count(), 2)
        self.assertEqual([item.amount for item in result], [Decimal('450.00')] * 2)
        self.assertNotEqual(result[0].installment_group, old_group)

    def test_installments_to_installments_with_custom_amount(self):

        installments = self.make_installments()
        result = self.update(installments[0], is_installment=True, installments=3,
                             installment_amount=Decimal('350.00'))

        self.assertEqual([item.amount for item in result], [Decimal('350.00')] * 3)
        self.assertEqual(Expense.objects.count(), 3)

    def test_editing_one_group_preserves_other_expenses(self):
        installments = self.make_installments()
        other_group = self.make_installments(title='Celular')
        other_user_group = self.make_installments(user=self.other_user)
        simple = self.make_simple()
        self.update(installments[0], is_installment=True, installments=2)

        self.assertEqual(Expense.objects.count(), 9)
        self.assertTrue(Expense.objects.filter(pk=simple.pk).exists())
        self.assertEqual(Expense.objects.filter(installment_group=other_group[0].installment_group).count(), 3)
        self.assertEqual(Expense.objects.filter(installment_group=other_user_group[0].installment_group).count(), 3)

    def test_invalid_conversion_rolls_back_deleted_simple(self):
        expense = self.make_simple()

        expense_id = expense.pk

        with self.assertRaises(ValueError):
            self.update(expense, is_installment=True, installments=49)

        self.assertTrue(Expense.objects.filter(pk=expense_id).exists())
        self.assertEqual(Expense.objects.count(), 1)

    def test_invalid_conversion_rolls_back_deleted_installments(self):
        installments = self.make_installments()
        group = installments[0].installment_group

        with self.assertRaises(ValueError):
            self.update(installments[1], is_installment=True, installments=49)

        self.assertEqual(Expense.objects.filter(installment_group=group).count(), 3)

    def test_simple_update_does_not_change_another_users_record(self):

        other = self.make_simple(user=self.other_user)
        expense = self.make_simple()
        self.update(expense)
        other.refresh_from_db()

        self.assertEqual(other.title, 'Mercado')
        self.assertEqual(other.amount, Decimal('150.00'))

    def test_edit_installments_preserves_payment_status(self):
        installments = self.make_installments()

        update_payment_status(installments[0], True)

        self.update(
            installments[1],
            is_installment=True,
            installments=3
        )

        updated_installments = Expense.objects.filter(
            user=self.user,
            title='Atualizada'
        ).order_by('installment_number')

        self.assertEqual(updated_installments.count(), 3)

        self.assertTrue(updated_installments[0].is_paid)
        self.assertFalse(updated_installments[1].is_paid)
        self.assertFalse(updated_installments[2].is_paid)

    def make_recurring(self):
        recurring = RecurringExpense.objects.create(
            user=self.user,
            title='Internet',
            amount=Decimal('120.00'),
            category='lazer',
            day_of_month=10,
            start_date=date(2026, 1, 10)
        )

        return Expense.objects.create(
            user=self.user,
            title='Internet',
            amount=Decimal('120.00'),
            date=date(2026, 10, 10),
            category='lazer',
            recurring_expense=recurring
        )

    def test_recurring_to_recurring(self):
        expense = self.make_recurring()
        recurring = expense.recurring_expense

        result = self.update(
            expense,
            is_recurring=True
        )

        expense.refresh_from_db()
        recurring.refresh_from_db()

        self.assertEqual(result.pk, expense.pk)

        self.assertEqual(expense.title, 'Atualizada')
        self.assertEqual(expense.amount, Decimal('900.00'))
        self.assertEqual(expense.date, date(2026, 11, 15))
        self.assertEqual(expense.category, 'compras')

        self.assertEqual(recurring.title, 'Atualizada')
        self.assertEqual(recurring.amount, Decimal('900.00'))
        self.assertEqual(recurring.category, 'compras')
        self.assertEqual(recurring.day_of_month, 15)
        self.assertTrue(recurring.is_active)

        self.assertEqual(Expense.objects.count(), 1)

    def test_recurring_to_recurring_rejects_existing_date(self):
        expense = self.make_recurring()
        recurring = expense.recurring_expense

        Expense.objects.create(
            user=self.user,
            title='Outra ocorrência',
            amount=Decimal('120.00'),
            date=date(2026, 11, 15),
            category='lazer',
            recurring_expense=recurring
        )

        with self.assertRaises(ValueError):
            self.update(
                expense,
                is_recurring=True
            )

        expense.refresh_from_db()

        self.assertEqual(expense.title, 'Internet')
        self.assertEqual(expense.date, date(2026, 10, 10))
        self.assertEqual(Expense.objects.count(), 2)

    def test_recurring_to_simple(self):
        expense = self.make_recurring()
        recurring = expense.recurring_expense

        result = self.update(expense)

        expense.refresh_from_db()
        recurring.refresh_from_db()

        self.assertEqual(result.pk, expense.pk)
        self.assertIsNone(expense.recurring_expense_id)

        self.assertFalse(recurring.is_active)

        self.assertEqual(expense.title, 'Atualizada')
        self.assertEqual(expense.amount, Decimal('900.00'))
        self.assertEqual(expense.date, date(2026, 11, 15))
        self.assertEqual(expense.category, 'compras')

        self.assertEqual(Expense.objects.count(), 1)

    def test_simple_to_recurring(self):
        expense = self.make_simple()
        old_id = expense.pk

        result = self.update(
            expense,
            is_recurring=True
        )

        expense.refresh_from_db()

        self.assertEqual(result.pk, old_id)
        self.assertIsNotNone(expense.recurring_expense_id)

        recurring = expense.recurring_expense

        self.assertEqual(recurring.user, self.user)
        self.assertEqual(recurring.title, 'Atualizada')
        self.assertEqual(recurring.amount, Decimal('900.00'))
        self.assertEqual(recurring.category, 'compras')
        self.assertEqual(recurring.day_of_month, 15)
        self.assertEqual(recurring.start_date, date(2026, 11, 15))

        self.assertEqual(Expense.objects.count(), 1)
        self.assertEqual(RecurringExpense.objects.count(), 1)

    def test_installments_to_recurring_is_not_allowed(self):
        installments = self.make_installments()

        with self.assertRaises(ValueError):
            self.update(
                installments[0],
                is_recurring=True
            )

        self.assertEqual(Expense.objects.count(), 3)

    def test_recurring_to_installments_is_not_allowed(self):
        expense = self.make_recurring()

        with self.assertRaises(ValueError):
            self.update(
                expense,
                is_installment=True,
                installments=3
            )

        self.assertEqual(Expense.objects.count(), 1)

        expense.refresh_from_db()

        self.assertIsNotNone(expense.recurring_expense_id)

    def test_installments_to_installments_without_paid_installments(self):
        installments = self.make_installments()

        result = self.update(
            installments[0],
            is_installment=True,
            installments=2
        )

        self.assertEqual(len(result), 2)
        self.assertFalse(any(item.is_paid for item in result))
        self.assertEqual(Expense.objects.count(), 2)


class UpdatePaymentStatusServiceTests(TestCase):

    def setUp(self):
        self.user = User.objects.create_user(
            username='test_payment_user',
            password='TestPassword123!'
        )

        self.expense = Expense.objects.create(
            user=self.user,
            title='Mercado',
            amount=Decimal('200.00'),
            date=date(2026, 10, 15),
            category='alimentacao'
        )

    def test_mark_expense_as_paid(self):
        update_payment_status(self.expense, True)

        self.expense.refresh_from_db()
        self.assertTrue(self.expense.is_paid)

    def test_revert_expense_to_pending(self):
        self.expense.is_paid = True
        self.expense.save()

        update_payment_status(self.expense, False)

        self.expense.refresh_from_db()

        self.assertFalse(self.expense.is_paid)

    def test_payment_of_one_installment_does_not_affect_others(self):
        installments = create_installment_expenses(
            user=self.user,
            title='Notebook',
            amount=Decimal('900.00'),
            date=date(2026, 10, 15),
            category='compras',
            installments=3
        )

        update_payment_status(installments[1], True)

        for installment in installments:
            installment.refresh_from_db()

        self.assertFalse(installments[0].is_paid)
        self.assertTrue(installments[1].is_paid)
        self.assertFalse(installments[2].is_paid)


class TestMonthlyFinancialSummaryService(TestCase):

    def setUp(self):
        User = get_user_model()

        self.user = User.objects.create_user(
            username='usuario_dashboard',
            email='dashboard@example.com',
            password='SenhaTeste123!'
        )

        self.other_user = User.objects.create_user(
            username='outro_usuario',
            email='outro@example.com',
            password='SenhaTeste123!'
        )

    def create_test_expense(
        self,
        amount,
        expense_date,
        is_paid=False,
        user=None
    ):
        return Expense.objects.create(
            user=user or self.user,
            title='Despesa de teste',
            amount=amount,
            date=expense_date,
            category='outros',
            is_paid=is_paid
        )

    def test_monthly_summary_calculates_paid_and_pending_expenses(self):
        self.create_test_expense(
            Decimal('100.00'),
            date(2026, 10, 5),
            is_paid=True
        )

        self.create_test_expense(
            Decimal('50.00'),
            date(2026, 10, 10),
            is_paid=False
        )

        summary = get_monthly_financial_summary(
            self.user, 2026, 10
        )

        self.assertEqual(summary['total_expenses'], Decimal('150.00'))
        self.assertEqual(summary['total_paid'], Decimal('100.00'))
        self.assertEqual(summary['total_pending'], Decimal('50.00')
        )

    def test_monthly_summary_returns_zero_without_expenses(self):
        summary = get_monthly_financial_summary(
            self.user, 2026, 10
        )

        self.assertEqual(summary['total_expenses'], Decimal('0.00'))
        self.assertEqual(summary['total_paid'], Decimal('0.00'))
        self.assertEqual(summary['total_pending'], Decimal('0.00'))

    def test_monthly_summary_filters_by_user(self):
        self.create_test_expense(
            Decimal('100.00'),
            date(2026, 10, 5)
        )

        self.create_test_expense(
            Decimal('500.00'),
            date(2026, 10, 5),
            user=self.other_user
        )

        summary = get_monthly_financial_summary(
            self.user, 2026, 10
        )

        self.assertEqual(summary['total_expenses'], Decimal('100.00'))

    def test_monthly_summary_filters_by_month_and_year(self):
        self.create_test_expense(
            Decimal('100.00'),
            date(2026, 10, 5)
        )

        self.create_test_expense(
            Decimal('200.00'),
            date(2026, 9, 5)
        )

        self.create_test_expense(
            Decimal('300.00'),
            date(2025, 10, 5)
        )

        summary = get_monthly_financial_summary(
            self.user, 2026, 10
        )

        self.assertEqual(summary['total_expenses'], Decimal('100.00'))


class TestMonthlyExpensesByCategoryService(TestCase):

    def setUp(self):
        User = get_user_model()

        self.user = User.objects.create_user(
            username='usuario_categorias',
            email='categorias@example.com',
            password='SenhaTeste123!'
        )

        self.other_user = User.objects.create_user(
            username='outro_categorias',
            email='outro_categorias@example.com',
            password='SenhaTeste123!'
        )

    def create_test_expense(
        self,
        amount,
        category,
        expense_date,
        user=None
    ):
        return Expense.objects.create(
            user=user or self.user,
            title='Despesa de teste',
            amount=amount,
            date=expense_date,
            category=category
        )

    def test_expenses_are_grouped_and_sorted_by_category(self):
        self.create_test_expense(
            Decimal('100.00'),
            'alimentacao',
            date(2026, 10, 5)
        )

        self.create_test_expense(
            Decimal('50.00'),
            'alimentacao',
            date(2026, 10, 10)
        )

        self.create_test_expense(
            Decimal('200.00'),
            'moradia',
            date(2026, 10, 15)
        )

        result = get_monthly_expenses_by_category(
            self.user, 2026, 10
        )

        self.assertEqual(
            result,
            [
                {'category': 'Moradia', 'total': 200.0},
                {'category': 'Alimentação', 'total': 150.0},
            ]
        )

    def test_expenses_by_category_returns_empty_list_without_expenses(self):
        result = get_monthly_expenses_by_category(
            self.user, 2026, 10
        )

        self.assertEqual(result, [])

    def test_expenses_by_category_filters_by_user(self):
        self.create_test_expense(
            Decimal('100.00'),
            'alimentacao',
            date(2026, 10, 5)
        )

        self.create_test_expense(
            Decimal('500.00'),
            'moradia',
            date(2026, 10, 5),
            user=self.other_user
        )

        result = get_monthly_expenses_by_category(
            self.user, 2026, 10
        )

        self.assertEqual(result, [{'category': 'Alimentação', 'total': 100.0}])

    def test_expenses_by_category_filters_by_month_and_year(self):
        self.create_test_expense(
            Decimal('100.00'),
            'alimentacao',
            date(2026, 10, 5)
        )

        self.create_test_expense(
            Decimal('200.00'),
            'moradia',
            date(2026, 9, 5)
        )

        self.create_test_expense(
            Decimal('300.00'),
            'lazer',
            date(2025, 10, 5)
        )

        result = get_monthly_expenses_by_category(
            self.user, 2026, 10
        )

        self.assertEqual(result, [{'category': 'Alimentação', 'total': 100.0}])


class CreateRecurringOccurrenceIntegrityTest(TestCase):

    def setUp(self):
        self.user = User.objects.create_user(
            username='recurring_user',
            password='Teste123!'
        )

        self.recurring = RecurringExpense.objects.create(
            user=self.user,
            title='Internet',
            amount=Decimal('120.00'),
            category='lazer',
            day_of_month=10,
            start_date=date(2026, 1, 10)
        )

    def test_integrity_error_returns_existing_expense(self):
        existing_expense = Expense.objects.create(
            user=self.user,
            title='Internet',
            amount=Decimal('120.00'),
            date=date(2026, 2, 10),
            category='lazer',
            recurring_expense=self.recurring
        )

        mocked_queryset = Mock()
        mocked_queryset.first.return_value = None

        with patch(
            'expenses.services.Expense.objects.filter',
            return_value=mocked_queryset
        ), patch(
            'expenses.services.Expense.objects.create',
            side_effect=IntegrityError
        ):
            result = create_recurring_occurrence(
                self.recurring,
                2026,
                2
            )

        self.assertEqual(result.pk, existing_expense.pk)

        # A consulta real acontece depois que os mocks são removidos.
        self.assertEqual(
            Expense.objects.filter(
                recurring_expense=self.recurring
            ).count(),
            1
        )


class GetTotalPendingExpensesTest(TestCase):

    def setUp(self):
        self.user = User.objects.create_user(
            username='pending_user',
            password='Teste123!'
        )

        self.other_user = User.objects.create_user(
            username='other_pending_user',
            password='Teste123!'
        )

        self.today = timezone.localdate()

    def create_expense(
        self,
        title,
        amount,
        expense_date,
        is_paid=False,
        user=None
    ):
        return Expense.objects.create(
            user=user or self.user,
            title=title,
            amount=Decimal(amount),
            date=expense_date,
            category='outros',
            is_paid=is_paid
        )

    def test_returns_only_overdue_pending_expenses(self):
        self.create_expense(
            'Internet',
            '120.00',
            self.today - timedelta(days=5)
        )

        self.create_expense(
            'Energia',
            '180.00',
            self.today,
        )

        self.create_expense(
            'Mercado',
            '200.00',
            self.today - timedelta(days=2),
            is_paid=True
        )

        self.create_expense(
            'Aluguel futuro',
            '1000.00',
            self.today + timedelta(days=5)
        )

        total = get_total_pending_expenses(self.user)

        self.assertEqual(total, Decimal('300.00'))

    def test_filters_expenses_by_user(self):
        self.create_expense(
            'Internet',
            '120.00',
            self.today
        )

        self.create_expense(
            'Energia de outro usuário',
            '250.00',
            self.today,
            user=self.other_user
        )

        total = get_total_pending_expenses(self.user)

        self.assertEqual(total, Decimal('120.00'))

    def test_returns_zero_without_pending_expenses(self):
        total = get_total_pending_expenses(self.user)

        self.assertEqual(total, Decimal('0.00'))

    def test_returns_zero_when_all_expenses_are_paid(self):
        self.create_expense(
            'Internet',
            '120.00',
            self.today,
            is_paid=True
        )

        total = get_total_pending_expenses(self.user)

        self.assertEqual(total, Decimal('0.00'))


class RecurringExpenseServiceTest(TestCase):

    def setUp(self):
        self.user = User.objects.create_user(
            username='recurring_service_user',
            password='Teste123!'
        )

        self.recurring = RecurringExpense.objects.create(
            user=self.user,
            title='Internet',
            amount=Decimal('120.00'),
            category='lazer',
            day_of_month=10,
            start_date=date(2026, 1, 10)
        )

    def test_create_recurring_expense(self):
        recurring, expense = create_recurring_expense(
            user=self.user,
            title='Aluguel',
            amount=Decimal('1500.00'),
            date=date(2026, 9, 5),
            category='moradia'
        )

        self.assertEqual(RecurringExpense.objects.count(), 2)
        self.assertEqual(Expense.objects.count(), 1)

        self.assertEqual(recurring.title, 'Aluguel')
        self.assertEqual(recurring.amount, Decimal('1500.00'))
        self.assertEqual(recurring.day_of_month, 5)
        self.assertEqual(recurring.start_date, date(2026, 9, 5))
        self.assertTrue(recurring.is_active)

        self.assertEqual(expense.recurring_expense, recurring)
        self.assertEqual(expense.date, date(2026, 9, 5))

    def test_create_recurring_expense_with_invalid_amount(self):
        with self.assertRaises(ValueError):
            create_recurring_expense(
                user=self.user,
                title='Aluguel',
                amount=Decimal('0.00'),
                date=date(2026, 9, 5),
                category='moradia'
            )

        self.assertEqual(RecurringExpense.objects.count(), 1)
        self.assertEqual(Expense.objects.count(), 0)

    def test_get_recurring_occurrence_date(self):
        result = get_recurring_occurrence_date(
            self.recurring,
            2026,
            2
        )

        self.assertEqual(result, date(2026, 2, 10))

    def test_get_recurring_occurrence_date_adjusts_day_at_month_end(self):
        self.recurring.day_of_month = 31

        result = get_recurring_occurrence_date(
            self.recurring,
            2026,
            2
        )

        self.assertEqual(result, date(2026, 2, 28))

    def test_create_recurring_occurrence(self):
        expense = create_recurring_occurrence(
            self.recurring,
            2026,
            2
        )

        self.assertIsNotNone(expense)
        self.assertEqual(expense.date, date(2026, 2, 10))
        self.assertEqual(expense.recurring_expense, self.recurring)
        self.assertEqual(Expense.objects.count(), 1)

    def test_create_recurring_occurrence_does_not_duplicate_existing(self):
        existing = Expense.objects.create(
            user=self.user,
            title='Internet',
            amount=Decimal('120.00'),
            date=date(2026, 2, 10),
            category='lazer',
            recurring_expense=self.recurring
        )

        result = create_recurring_occurrence(
            self.recurring,
            2026,
            2
        )

        self.assertEqual(result.pk, existing.pk)
        self.assertEqual(Expense.objects.count(), 1)

    def test_create_recurring_occurrence_returns_none_before_start_date(self):
        result = create_recurring_occurrence(
            self.recurring,
            2025,
            12
        )

        self.assertIsNone(result)
        self.assertEqual(Expense.objects.count(), 0)

    def test_create_recurring_occurrence_rejects_inactive_recurrence(self):
        self.recurring.is_active = False
        self.recurring.save(update_fields=['is_active'])

        with self.assertRaises(ValueError):
            create_recurring_occurrence(
                self.recurring,
                2026,
                2
            )

        self.assertEqual(Expense.objects.count(), 0)

    def test_generate_monthly_recurring_expenses(self):
        created = generate_monthly_recurring_expenses(
            2026,
            2
        )

        self.assertEqual(len(created), 1)
        self.assertEqual(created[0].date, date(2026, 2, 10))
        self.assertEqual(Expense.objects.count(), 1)

    def test_generate_monthly_skips_existing_occurrence(self):
        Expense.objects.create(
            user=self.user,
            title='Internet',
            amount=Decimal('120.00'),
            date=date(2026, 2, 10),
            category='lazer',
            recurring_expense=self.recurring
        )

        created = generate_monthly_recurring_expenses(
            2026,
            2
        )

        self.assertEqual(created, [])
        self.assertEqual(Expense.objects.count(), 1)

    def test_generate_monthly_skips_occurrence_before_start_date(self):
        created = generate_monthly_recurring_expenses(
            2025,
            12
        )

        self.assertEqual(created, [])
        self.assertEqual(Expense.objects.count(), 0)

    def test_generate_monthly_ignores_inactive_recurrences(self):
        self.recurring.is_active = False
        self.recurring.save(update_fields=['is_active'])

        created = generate_monthly_recurring_expenses(
            2026,
            2
        )

        self.assertEqual(created, [])
        self.assertEqual(Expense.objects.count(), 0)