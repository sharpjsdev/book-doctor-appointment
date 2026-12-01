import { useState } from 'react'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import { servicesApi } from '../services/api'
import { useAuth } from '../features/auth/AuthContext'
import { Plus, Trash2, Pencil, X } from 'lucide-react'

type ServiceRow = {
  id: string
  name: string
  description?: string | null
  price?: number | null
  duration_minutes: number
  buffer_minutes?: number
  category: string
}

export default function ServicesPage() {
  const { tenant } = useAuth()
  const qc = useQueryClient()
  const [name, setName] = useState('')
  const [description, setDescription] = useState('')
  const [price, setPrice] = useState('500')
  const [duration, setDuration] = useState('20')
  const [category, setCategory] = useState('consultation')
  const [statusMsg, setStatusMsg] = useState('')

  // Edit modal state
  const [editing, setEditing] = useState<ServiceRow | null>(null)
  const [editName, setEditName] = useState('')
  const [editDesc, setEditDesc] = useState('')
  const [editPrice, setEditPrice] = useState('')
  const [editDuration, setEditDuration] = useState('20')
  const [editBuffer, setEditBuffer] = useState('5')
  const [editCategory, setEditCategory] = useState('consultation')

  const { data: servicesRes } = useQuery({
    queryKey: ['services'],
    queryFn: () => servicesApi.list(),
    enabled: !!tenant,
  })

  const createService = useMutation({
    mutationFn: () =>
      servicesApi.create({
        name,
        description: description.trim() || null,
        price: Number(price),
        duration_minutes: Number(duration),
        category,
      }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['services'] })
      setName('')
      setDescription('')
      setStatusMsg('Service added!')
    },
  })

  const updateService = useMutation({
    mutationFn: () => {
      if (!editing) throw new Error('No service selected')
      return servicesApi.update(editing.id, {
        name: editName.trim(),
        description: editDesc.trim() || null,
        price: editPrice === '' ? null : Number(editPrice),
        duration_minutes: Number(editDuration),
        buffer_minutes: Number(editBuffer) || 0,
        category: editCategory,
      })
    },
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['services'] })
      setEditing(null)
      setStatusMsg('Service updated!')
    },
  })

  const deleteService = useMutation({
    mutationFn: (id: string) => servicesApi.delete(id),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['services'] }),
  })

  const openEdit = (s: ServiceRow) => {
    setEditing(s)
    setEditName(s.name || '')
    setEditDesc(s.description || '')
    setEditPrice(s.price !== null && s.price !== undefined ? String(s.price) : '')
    setEditDuration(String(s.duration_minutes || 20))
    setEditBuffer(String(s.buffer_minutes ?? 0))
    setEditCategory(s.category || 'consultation')
    setStatusMsg('')
  }

  const services: ServiceRow[] = servicesRes?.data?.data || []

  return (
    <div>
      <div className="mb-6">
        <h1 className="text-2xl font-bold text-gray-900">Consultations & Services</h1>
        <p className="text-gray-500 text-sm">Configure consultation fees & durations</p>
      </div>

      {statusMsg && (
        <div className="mb-4 p-3 rounded-lg bg-green-50 border border-green-200 text-sm text-green-800">
          {statusMsg}
        </div>
      )}

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <div className="bg-white rounded-xl shadow-sm border border-gray-100 p-6">
          <h2 className="font-semibold text-gray-900 mb-4 flex items-center gap-2">
            <Plus className="w-4 h-4 text-primary-600" /> Add Service
          </h2>
          <form
            onSubmit={(e) => {
              e.preventDefault()
              createService.mutate()
            }}
            className="space-y-4"
          >
            <div>
              <label className="block text-xs font-medium text-gray-700 mb-1">Service Name</label>
              <input
                type="text"
                value={name}
                onChange={(e) => setName(e.target.value)}
                required
                placeholder="Pediatric Consultation"
                className="w-full border border-gray-300 rounded-lg px-3 py-2 text-sm"
              />
            </div>
            <div>
              <label className="block text-xs font-medium text-gray-700 mb-1">Description</label>
              <input
                type="text"
                value={description}
                onChange={(e) => setDescription(e.target.value)}
                placeholder="OPD consultation details"
                className="w-full border border-gray-300 rounded-lg px-3 py-2 text-sm"
              />
            </div>
            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="block text-xs font-medium text-gray-700 mb-1">Fee (INR)</label>
                <input
                  type="number"
                  value={price}
                  onChange={(e) => setPrice(e.target.value)}
                  required
                  className="w-full border border-gray-300 rounded-lg px-3 py-2 text-sm"
                />
              </div>
              <div>
                <label className="block text-xs font-medium text-gray-700 mb-1">Duration (min)</label>
                <input
                  type="number"
                  value={duration}
                  onChange={(e) => setDuration(e.target.value)}
                  required
                  className="w-full border border-gray-300 rounded-lg px-3 py-2 text-sm"
                />
              </div>
            </div>
            <div>
              <label className="block text-xs font-medium text-gray-700 mb-1">Category</label>
              <select
                value={category}
                onChange={(e) => setCategory(e.target.value)}
                className="w-full border border-gray-300 rounded-lg px-3 py-2 text-sm"
              >
                <option value="consultation">Consultation</option>
                <option value="follow_up">Follow-up</option>
                <option value="procedure">Procedure</option>
                <option value="diagnostic">Diagnostic</option>
              </select>
            </div>
            <button
              type="submit"
              disabled={createService.isPending}
              className="w-full bg-primary-600 text-white py-2 rounded-lg text-sm font-medium hover:bg-primary-700 disabled:opacity-50"
            >
              Add Service
            </button>
          </form>
        </div>

        <div className="lg:col-span-2 bg-white rounded-xl shadow-sm border border-gray-100 overflow-hidden">
          <table className="w-full text-sm">
            <thead className="bg-gray-50 text-gray-500 text-left">
              <tr>
                <th className="px-4 py-3 font-medium">Service</th>
                <th className="px-4 py-3 font-medium">Category</th>
                <th className="px-4 py-3 font-medium">Duration</th>
                <th className="px-4 py-3 font-medium">Fee</th>
                <th className="px-4 py-3 text-right font-medium">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-gray-100">
              {services.map((s) => (
                <tr key={s.id} className="hover:bg-gray-50">
                  <td className="px-4 py-3">
                    <div className="font-medium text-gray-900">{s.name}</div>
                    {s.description && <div className="text-xs text-gray-400">{s.description}</div>}
                  </td>
                  <td className="px-4 py-3 capitalize text-gray-600">{s.category?.replace('_', ' ')}</td>
                  <td className="px-4 py-3 text-gray-600">{s.duration_minutes} min</td>
                  <td className="px-4 py-3 font-medium text-gray-900">₹{s.price}</td>
                  <td className="px-4 py-3 text-right space-x-2">
                    <button
                      onClick={() => openEdit(s)}
                      title="Edit Service"
                      className="inline-flex items-center gap-1 text-xs text-primary-600 hover:bg-primary-50 px-2.5 py-1 rounded-lg border border-primary-200"
                    >
                      <Pencil className="w-3.5 h-3.5" /> Edit
                    </button>
                    <button
                      onClick={() => {
                        if (confirm(`Delete ${s.name}?`)) deleteService.mutate(s.id)
                      }}
                      title="Delete"
                      className="text-gray-400 hover:text-red-600 align-middle"
                    >
                      <Trash2 className="w-4 h-4 inline" />
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      {editing && (
        <div className="fixed inset-0 bg-black/40 flex items-center justify-center z-50 p-4">
          <div className="bg-white rounded-2xl shadow-xl w-full max-w-md">
            <div className="flex items-center justify-between p-5 border-b">
              <h2 className="font-semibold text-gray-900 text-lg flex items-center gap-2">
                <Pencil className="w-4 h-4 text-primary-600" /> Edit Service
              </h2>
              <button onClick={() => setEditing(null)} className="text-gray-400 hover:text-gray-600">
                <X className="w-5 h-5" />
              </button>
            </div>
            <form
              onSubmit={(e) => {
                e.preventDefault()
                updateService.mutate()
              }}
              className="p-5 space-y-4"
            >
              <div>
                <label className="block text-xs font-medium text-gray-700 mb-1">Service Name *</label>
                <input
                  type="text"
                  value={editName}
                  onChange={(e) => setEditName(e.target.value)}
                  required
                  className="w-full border border-gray-300 rounded-lg px-3 py-2 text-sm"
                />
              </div>
              <div>
                <label className="block text-xs font-medium text-gray-700 mb-1">Description</label>
                <input
                  type="text"
                  value={editDesc}
                  onChange={(e) => setEditDesc(e.target.value)}
                  className="w-full border border-gray-300 rounded-lg px-3 py-2 text-sm"
                />
              </div>
              <div className="grid grid-cols-3 gap-3">
                <div>
                  <label className="block text-xs font-medium text-gray-700 mb-1">Fee (INR)</label>
                  <input
                    type="number"
                    value={editPrice}
                    onChange={(e) => setEditPrice(e.target.value)}
                    required
                    className="w-full border border-gray-300 rounded-lg px-3 py-2 text-sm"
                  />
                </div>
                <div>
                  <label className="block text-xs font-medium text-gray-700 mb-1">Duration (m)</label>
                  <input
                    type="number"
                    value={editDuration}
                    onChange={(e) => setEditDuration(e.target.value)}
                    required
                    min={5}
                    className="w-full border border-gray-300 rounded-lg px-3 py-2 text-sm"
                  />
                </div>
                <div>
                  <label className="block text-xs font-medium text-gray-700 mb-1">Buffer (m)</label>
                  <input
                    type="number"
                    value={editBuffer}
                    onChange={(e) => setEditBuffer(e.target.value)}
                    min={0}
                    className="w-full border border-gray-300 rounded-lg px-3 py-2 text-sm"
                  />
                </div>
              </div>
              <div>
                <label className="block text-xs font-medium text-gray-700 mb-1">Category</label>
                <select
                  value={editCategory}
                  onChange={(e) => setEditCategory(e.target.value)}
                  className="w-full border border-gray-300 rounded-lg px-3 py-2 text-sm"
                >
                  <option value="consultation">Consultation</option>
                  <option value="follow_up">Follow-up</option>
                  <option value="procedure">Procedure</option>
                  <option value="diagnostic">Diagnostic</option>
                </select>
              </div>
              <div className="flex justify-end gap-2 pt-2">
                <button
                  type="button"
                  onClick={() => setEditing(null)}
                  className="px-4 py-2 text-sm text-gray-600 hover:bg-gray-100 rounded-lg"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={updateService.isPending}
                  className="px-4 py-2 text-sm bg-primary-600 text-white rounded-lg font-medium hover:bg-primary-700 disabled:opacity-50"
                >
                  {updateService.isPending ? 'Saving…' : 'Save Changes'}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  )
}
