import { FormEvent, useState } from 'react'
import { Bot, Send } from 'lucide-react'
import { useNavigate } from 'react-router-dom'
import { useAuth } from '../context/AuthContext'
import { useData } from '../context/DataContext'
import { Btn, Card, Field, inp } from '../components/ui'
import { api } from '../services/api'
import {
  AIDraft,
  AIFlowerFields,
  AIFoodFields,
  AIParseResponse,
  CONTAMINATION_OPTIONS,
  FLOWER_CONDITIONS,
  FOOD_CATEGORIES,
  RecoveryMode,
  saveListingPrefill,
  toListingPrefill,
} from '../services/ai'
import type { LType } from '../types'

interface EditableDraft {
  listingType: LType
  foodName: string
  category: string
  flowerType: string
  condition: string
  contamination: string
  quantityKg: string
  preparedAt: string
  storageCondition: string
  storageDetails: string
  recoveryMode: RecoveryMode
  askingPrice: string
  pickupDeadline: string
  city: string
  missingFields: string[]
}

const text = (v: string | number | null | undefined) => v === null || v === undefined ? '' : String(v)
const positiveOrNull = (v: string) => {
  const n = Number(v)
  return v.trim() && Number.isFinite(n) && n > 0 ? n : null
}
const priceOrNull = (v: string) => {
  const n = Number(v)
  return v.trim() && Number.isFinite(n) && n >= 0 ? n : null
}

function editableFrom(draft: AIDraft): EditableDraft {
  const f = draft.fields
  const base: EditableDraft = {
    listingType: draft.listingType,
    foodName: '',
    category: '',
    flowerType: '',
    condition: '',
    contamination: '',
    quantityKg: text(f.quantityKg),
    preparedAt: '',
    storageCondition: '',
    storageDetails: '',
    recoveryMode: f.recoveryMode === 'SELL' ? 'SELL' : 'DONATE',
    askingPrice: text(f.askingPrice),
    pickupDeadline: text(f.pickupDeadline),
    city: text(f.city),
    missingFields: [...f.missingFields],
  }
  if (draft.listingType === 'FOOD') {
    const food = f as AIFoodFields
    return {
      ...base,
      foodName: text(food.foodName),
      category: text(food.category),
      preparedAt: text(food.preparedAt),
      storageCondition: text(food.storageCondition),
      storageDetails: text(food.storageDetails),
    }
  }
  const flower = f as AIFlowerFields
  return {
    ...base,
    flowerType: text(flower.flowerType),
    condition: text(flower.condition),
    contamination: flower.contamination?.join(', ') ?? '',
  }
}

function aiFrom(draft: EditableDraft): AIDraft {
  const common = {
    quantityKg: positiveOrNull(draft.quantityKg),
    recoveryMode: draft.recoveryMode,
    askingPrice: priceOrNull(draft.askingPrice),
    pickupDeadline: draft.pickupDeadline || null,
    city: draft.city || null,
    missingFields: draft.missingFields,
  }
  if (draft.listingType === 'FOOD') {
    const fields: AIFoodFields = {
      ...common,
      foodName: draft.foodName || null,
      category: draft.category || null,
      preparedAt: draft.preparedAt || null,
      storageCondition: draft.storageCondition || null,
      storageDetails: draft.storageDetails || null,
    }
    return { listingType: 'FOOD', fields }
  }
  const fields: AIFlowerFields = {
    ...common,
    flowerType: draft.flowerType || null,
    condition: draft.condition || null,
    contamination: draft.contamination.split(',').map(x => x.trim().toUpperCase()).filter(Boolean),
  }
  return { listingType: 'FLOWER', fields }
}

export default function Assistant() {
  const navigate = useNavigate()
  const { user } = useAuth()
  const { weddings } = useData()
  const [text, setText] = useState('')
  const [kind, setKind] = useState<'' | LType>('')
  const [busy, setBusy] = useState(false)
  const [drafts, setDrafts] = useState<EditableDraft[]>([])
  const [err, setErr] = useState('')
  const [notice, setNotice] = useState('')
  const [securityNote, setSecurityNote] = useState<string | null>(null)

  if (user && !['ORGANIZER', 'ADMIN'].includes(user.role)) {
    return <Card><h1 className="text-2xl">AI assistant</h1>
      <p className="mt-2 text-sm text-stone-600">Organizer access is required to prepare listing drafts. The assistant does not publish anything.</p></Card>
  }

  const ask = async (e: FormEvent) => {
    e.preventDefault()
    if (text.trim().length < 8) return setErr('Describe what is left, for example: 15 kg marigold flowers, we want to sell them.')
    setBusy(true); setErr(''); setNotice(''); setSecurityNote(null); setDrafts([])
    try {
      const res = await api<AIParseResponse>('/agent/parse-listing', 'POST', {
        text: text.trim(),
        ...(kind ? { listingType: kind } : {}),
      })
      if (!res.drafts?.length) return setErr('The assistant could not identify a listing. Include a quantity and a food or flower type.')
      setDrafts(res.drafts.map(editableFrom))
      setSecurityNote(res.securityNote ?? null)
      setNotice(res.message)
    } catch (e) {
      setErr(e instanceof Error ? e.message : 'The assistant could not prepare a draft. Please try again.')
    } finally {
      setBusy(false)
    }
  }

  const edit = (i: number, patch: Partial<EditableDraft>) =>
    setDrafts(ds => ds.map((d, j) => j === i ? { ...d, ...patch } : d))

  const continueInLoop = (i: number) => {
    const draft = drafts[i]
    if (!(Number(draft.quantityKg) > 0)) return setErr('Enter a positive quantity before continuing.')
    const wedding = weddings.find(w => w.organizerId === user?.id)
    if (!wedding) return setErr('Register a wedding first so the listing form has somewhere to attach this draft.')
    saveListingPrefill(toListingPrefill(aiFrom(draft), wedding.id))
    navigate(draft.listingType === 'FOOD' ? '/app/food' : '/app/flowers')
  }

  return <>
    <div>
      <h1 className="flex items-center gap-2 text-2xl"><Bot />AI assistant</h1>
      <p className="text-sm text-stone-600">Describe wedding leftovers. Review and edit the extracted draft, then continue to the existing listing form. Nothing is published by the AI.</p>
    </div>

    <Card>
      <form onSubmit={ask} className="space-y-3">
        <Field label="What is left after the wedding?" error={err}>
          <textarea rows={3} className={inp} value={text} onChange={e => setText(e.target.value)}
            placeholder="We have 20 kg cooked rice kept covered in the refrigerator in Pune, donate by 8 pm. Also 15 kg marigold flowers with plastic strings." />
        </Field>
        <div className="grid gap-3 sm:grid-cols-2">
          <Field label="Limit extraction (optional)">
            <select className={inp} value={kind} onChange={e => setKind(e.target.value as '' | LType)}>
              <option value="">Auto-detect food and flowers</option>
              <option value="FOOD">Food only</option>
              <option value="FLOWER">Flowers only</option>
            </select>
          </Field>
          <div className="flex items-end"><Btn busy={busy} type="submit"><Send size={14} />{busy ? 'Preparing draft…' : 'Create drafts'}</Btn></div>
        </div>
      </form>
      {notice && <p className="mt-3 rounded-xl bg-green-50 p-3 text-sm text-green-800">{notice}</p>}
      {securityNote && <p role="status" className="mt-2 rounded-xl bg-amber-50 p-3 text-sm text-amber-800">{securityNote}</p>}
    </Card>

    {drafts.map((d, i) => <Card key={i} className="pop space-y-3">
      <div className="flex items-center justify-between gap-3">
        <h2 className="text-lg">Draft {i + 1}: {d.listingType === 'FOOD' ? 'food' : 'flower'} listing</h2>
        <Btn v="o" onClick={() => setDrafts(ds => ds.filter((_, j) => j !== i))}>Discard</Btn>
      </div>

      {d.missingFields.length > 0 && <p className="rounded-xl bg-amber-50 p-3 text-xs text-amber-800">
        Missing or unclear: {d.missingFields.join(', ')}. Fill these in before publishing.
      </p>}

      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        {d.listingType === 'FOOD' ? <>
          <Field label="Food name"><input className={inp} value={d.foodName} onChange={e => edit(i, { foodName: e.target.value })} /></Field>
          <Field label="Category">
            <select className={inp} value={d.category} onChange={e => edit(i, { category: e.target.value })}>
              <option value="">Select category</option>
              {FOOD_CATEGORIES.map(c => <option key={c} value={c}>{c}</option>)}
              {d.category && !FOOD_CATEGORIES.includes(d.category) && <option value={d.category}>{d.category}</option>}
            </select>
          </Field>
          <Field label="Prepared at"><input className={inp} value={d.preparedAt} onChange={e => edit(i, { preparedAt: e.target.value })} placeholder="e.g. 5 pm" /></Field>
          <Field label="Storage condition"><input className={inp} value={d.storageCondition} onChange={e => edit(i, { storageCondition: e.target.value })} /></Field>
          <Field label="Storage details"><input className={inp} value={d.storageDetails} onChange={e => edit(i, { storageDetails: e.target.value })} /></Field>
        </> : <>
          <Field label="Flower type"><input className={inp} value={d.flowerType} onChange={e => edit(i, { flowerType: e.target.value })} /></Field>
          <Field label="Condition">
            <select className={inp} value={d.condition} onChange={e => edit(i, { condition: e.target.value })}>
              <option value="">Select condition</option>
              {FLOWER_CONDITIONS.map(c => <option key={c} value={c}>{c}</option>)}
              {d.condition && !FLOWER_CONDITIONS.includes(d.condition) && <option value={d.condition}>{d.condition}</option>}
            </select>
          </Field>
          <Field label="Contamination (comma separated)">
            <input className={inp} value={d.contamination} onChange={e => edit(i, { contamination: e.target.value })} placeholder="NONE, PLASTIC, WIRE" />
            <span className="mt-1 block text-xs text-stone-500">Known options: {CONTAMINATION_OPTIONS.join(', ')}</span>
          </Field>
        </>}

        <Field label="Quantity (kg)"><input type="number" min="0" className={inp} value={d.quantityKg} onChange={e => edit(i, { quantityKg: e.target.value })} /></Field>
        <Field label="Recovery">
          <select className={inp} value={d.recoveryMode} onChange={e => edit(i, { recoveryMode: e.target.value as RecoveryMode })}>
            <option value="DONATE">Donate</option>
            <option value="SELL">Sell</option>
          </select>
        </Field>
        {d.recoveryMode === 'SELL' && <Field label="Asking price (₹)"><input type="number" min="0" className={inp} value={d.askingPrice} onChange={e => edit(i, { askingPrice: e.target.value })} /></Field>}
        <Field label="Pickup deadline"><input className={inp} value={d.pickupDeadline} onChange={e => edit(i, { pickupDeadline: e.target.value })} placeholder="e.g. tomorrow 10 am" /></Field>
        <Field label="City"><input className={inp} value={d.city} onChange={e => edit(i, { city: e.target.value })} /></Field>
      </div>

      {d.listingType === 'FOOD'
        ? <p className="text-xs text-amber-700">Food requires review by an authorized human. The assistant never certifies food as safe or eligible.</p>
        : <p className="text-xs text-amber-700">Report contamination accurately. The assistant does not claim any recycler has accepted this material.</p>}

      <div className="flex flex-wrap items-center gap-2">
        <Btn v="o" onClick={() => continueInLoop(i)}>Continue in {d.listingType === 'FOOD' ? 'FoodLoop' : 'FlowerLoop'}</Btn>
        <span className="text-xs text-stone-500">The form still requires your final review and publish action.</span>
      </div>
    </Card>)}
  </>
}
