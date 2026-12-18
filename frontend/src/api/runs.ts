import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useNavigate } from 'react-router'
import { base, Failure, request, type Run, type S } from '.'
export function retryRead(count: number, error: Error) {
  return (
    count < 2 && (error instanceof TypeError || (error instanceof Failure && (error.status ?? 0) >= 500))
  )
}
export function pending(status: S['Status']) {
  return status === 'queued' || status === 'running'
}
export function useSubmit() {
  const client = useQueryClient(),
    navigate = useNavigate()
  return useMutation({
    mutationFn: (body: S['Batch'] | S['Rerun']) => request<Run>(base + '/experiments', undefined, body),
    onSuccess: (run) => {
      client.invalidateQueries({ queryKey: ['history'] })
      navigate('/history/' + run.id)
    },
  })
}
export function useRun(id: string) {
  return useQuery({
    queryKey: ['run', id],
    enabled: !!id,
    retry: retryRead,
    queryFn: ({ signal }) => request<Run>(base + '/experiments/' + encodeURIComponent(id), signal),
    refetchInterval: (q) =>
      !q.state.error && q.state.data && pending(q.state.data.status) ? 1000 : false,
    staleTime: (q) => (q.state.data && !pending(q.state.data.status) ? Infinity : 0),
  })
}
