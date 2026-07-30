"""Shared Prisma client instance."""

from prisma import Prisma

prisma = Prisma(auto_register=True)
