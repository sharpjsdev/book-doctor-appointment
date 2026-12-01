import { useState } from 'react'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import { voiceApi } from '../services/api'
import { useAuth } from '../features/auth/AuthContext'
import { PhoneCall, PhoneForwarded, FileText } from 'lucide-react'

export default function CallsPage() {
  const { tenant } = useAuth()
  const qc = useQueryClient()
  const [selectedCallId, setSelectedCallId] = useState<string | null>(null)

  const { data: callsRes, isLoading } = useQuery({
    queryKey: ['calls'],
    queryFn: () => voiceApi.listCalls(),
    enabled: !!tenant,
  })

  const { data: detailRes } = useQuery({
    queryKey: ['call', selectedCallId],
    queryFn: () => voiceApi.getCall(selectedCallId!),
    enabled: !!selectedCallId,
  })

  const handoffMutation = useMutation({
    mutationFn: (id: string) => voiceApi.handoff(id),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['calls'] }),
  })

  const calls = callsRes?.data?.data || []
  const detail = detailRes?.data?.data

  return (
    <div>
      <div className="mb-6">
        <h1 className="text-2xl font-bold text-gray-900">Call History & Transcripts</h1>
        <p className="text-gray-500 text-sm">Inbound phone & browser voice sessions</p>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <div className="lg:col-span-2 bg-white rounded-xl shadow-sm border border-gray-100 overflow-hidden">
          {isLoading ? (
            <div className="p-8 text-center text-gray-400">Loading calls…</div>
          ) : calls.length === 0 ? (
            <div className="p-12 text-center text-gray-400">
              <PhoneCall className="w-10 h-10 mx-auto mb-2 opacity-40" />
              <p>No calls recorded yet</p>
            </div>
          ) : (
            <table className="w-full text-sm">
              <thead className="bg-gray-50 text-gray-500 text-left">
                <tr>
                  <th className="px-4 py-3 font-medium">Caller</th>
                  <th className="px-4 py-3 font-medium">Direction</th>
                  <th className="px-4 py-3 font-medium">Status</th>
                  <th className="px-4 py-3 font-medium text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-gray-100">
                {calls.map((c: any) => (
                  <tr
                    key={c.id}
                    onClick={() => setSelectedCallId(c.id)}
                    className={`cursor-pointer hover:bg-gray-50 ${
                      selectedCallId === c.id ? 'bg-primary-50/50' : ''
                    }`}
                  >
                    <td className="px-4 py-3 font-mono text-gray-900">{c.customer_phone || 'Browser Call'}</td>
                    <td className="px-4 py-3 capitalize text-gray-600">{c.direction}</td>
                    <td className="px-4 py-3 capitalize text-gray-700">{c.status}</td>
                    <td className="px-4 py-3 text-right">
                      {c.status !== 'transferred' && (
                        <button
                          onClick={(e) => {
                            e.stopPropagation()
                            handoffMutation.mutate(c.id)
                          }}
                          className="text-xs text-amber-600 hover:underline inline-flex items-center gap-1"
                        >
                          <PhoneForwarded className="w-3.5 h-3.5" /> Handoff
                        </button>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>

        <div className="bg-white rounded-xl shadow-sm border border-gray-100 p-6">
          <h2 className="font-semibold text-gray-900 mb-3 flex items-center gap-2">
            <FileText className="w-4 h-4 text-primary-600" /> Transcript
          </h2>
          {!selectedCallId ? (
            <p className="text-sm text-gray-400">Select a call to view its transcript.</p>
          ) : (
            <div className="text-sm text-gray-700 whitespace-pre-wrap max-h-96 overflow-y-auto">
              {detail?.transcript || 'No transcript available for this call yet.'}
            </div>
          )}
        </div>
      </div>
    </div>
  )
}
