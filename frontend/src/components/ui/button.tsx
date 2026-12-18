// Adapted from shadcn/ui (MIT), with local design tokens.
import { Slot } from '@radix-ui/react-slot'
import { cva, type VariantProps } from 'class-variance-authority'
import { twMerge } from 'tailwind-merge'
import { clsx } from 'clsx'
import type { ComponentProps } from 'react'
const button = cva(
  'inline-flex items-center justify-center gap-2 font-medium disabled:opacity-45 disabled:pointer-events-none',
  {
    variants: { variant: { default: 'primary', outline: 'outline-btn', ghost: 'ghost' } },
    defaultVariants: { variant: 'outline' },
  },
)
export function Button({
  variant,
  className,
  asChild,
  ...props
}: ComponentProps<'button'> & VariantProps<typeof button> & { asChild?: boolean }) {
  const Comp = asChild ? Slot : 'button'
  return <Comp className={twMerge(clsx('btn', button({ variant }), className))} {...props} />
}
