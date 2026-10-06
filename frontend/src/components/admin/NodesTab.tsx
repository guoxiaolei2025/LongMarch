// A03 战斗节点管理：点位 CRUD + 多语言名称/简介 + 战斗全套史料（中英双语）
import { useCallback, useEffect, useMemo, useState } from 'react'
import { adminApi } from '../../api'
import type { AdminBattle, AdminNode } from '../../types'
import {
  Collapse,
  Confirm,
  Empty,
  EnableBadge,
  FormRow,
  Loading,
  Modal,
  TipBar,
  errText,
  nodeTypeLabel,
  tt,
  type Lang,
} from './common'

interface NodeForm {
  id: number | null
  node_type: number
  node_sort: string
  longitude: string
  latitude: string
  icon_key: string
  enable: number
  name_zh: string
  name_en: string
  brief_zh: string
  brief_en: string
}

interface BattleForm {
  enemy_troop_num: string
  our_troop_num: string
  enemy_equipment: string
  our_equipment: string
  battle_start_date: string
  battle_end_date: string
  enable: number
  story_summary_zh: string
  battle_process_zh: string
  battle_significance_zh: string
  story_summary_en: string
  battle_process_en: string
  battle_significance_en: string
}

function emptyNode(): NodeForm {
  return {
    id: null,
    node_type: 2,
    node_sort: '',
    longitude: '',
    latitude: '',
    icon_key: '',
    enable: 1,
    name_zh: '',
    name_en: '',
    brief_zh: '',
    brief_en: '',
  }
}

function emptyBattle(): BattleForm {
  return {
    enemy_troop_num: '',
    our_troop_num: '',
    enemy_equipment: '',
    our_equipment: '',
    battle_start_date: '',
    battle_end_date: '',
    enable: 1,
    story_summary_zh: '',
    battle_process_zh: '',
    battle_significance_zh: '',
    story_summary_en: '',
    battle_process_en: '',
    battle_significance_en: '',
  }
}

function nodeToForm(n: AdminNode): NodeForm {
  return {
    id: n.id,
    node_type: n.node_type,
    node_sort: String(n.node_sort ?? ''),
    longitude: String(n.longitude ?? ''),
    latitude: String(n.latitude ?? ''),
    icon_key: n.icon_key ?? '',
    enable: n.enable,
    name_zh: n.name_zh ?? '',
    name_en: n.name_en ?? '',
    brief_zh: n.brief_zh ?? '',
    brief_en: n.brief_en ?? '',
  }
}

function battleToForm(b: AdminBattle): BattleForm {
  const zh = b.langs?.['zh-CN']
  const en = b.langs?.['en-US']
  return {
    enemy_troop_num: b.enemy_troop_num ?? '',
    our_troop_num: b.our_troop_num ?? '',
    enemy_equipment: b.enemy_equipment ?? '',
    our_equipment: b.our_equipment ?? '',
    battle_start_date: (b.battle_start_date ?? '').slice(0, 10),
    battle_end_date: (b.battle_end_date ?? '').slice(0, 10),
    enable: b.enable ?? 1,
    story_summary_zh: zh?.story_summary ?? '',
    battle_process_zh: zh?.battle_process ?? '',
    battle_significance_zh: zh?.battle_significance ?? '',
    story_summary_en: en?.story_summary ?? '',
    battle_process_en: en?.battle_process ?? '',
    battle_significance_en: en?.battle_significance ?? '',
  }
}

export default function NodesTab({ lang }: { lang: Lang }) {
  const [nodes, setNodes] = useState<AdminNode[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const [keyword, setKeyword] = useState('')
  const [typeFilter, setTypeFilter] = useState('all')

  const [nodeForm, setNodeForm] = useState<NodeForm | null>(null)
  const [battleForm, setBattleForm] = useState<BattleForm>(emptyBattle)
  const [formError, setFormError] = useState('')
  const [battleLoading, setBattleLoading] = useState(false)
  const [saving, setSaving] = useState(false)
  const [pendingDelete, setPendingDelete] = useState<AdminNode | null>(null)
  const [deleting, setDeleting] = useState(false)

  const load = useCallback(async () => {
    setLoading(true)
    setError('')
    try {
      setNodes(await adminApi.nodes())
    } catch (e) {
      setNodes([])
      setError(errText(e, lang))
    } finally {
      setLoading(false)
    }
  }, [lang])

  useEffect(() => {
    void load()
  }, [load])

  const filtered = useMemo(() => {
    const kw = keyword.trim().toLowerCase()
    return nodes.filter((n) => {
      if (typeFilter !== 'all' && String(n.node_type) !== typeFilter) return false
      if (!kw) return true
      const hay = [n.name_zh, n.name_en, n.icon_key, String(n.id)].filter(Boolean).join(' ').toLowerCase()
      return hay.includes(kw)
    })
  }, [nodes, keyword, typeFilter])

  const openCreate = () => {
    setFormError('')
    setNodeForm(emptyNode())
    setBattleForm(emptyBattle())
  }

  const openEdit = async (node: AdminNode) => {
    setFormError('')
    setNodeForm(nodeToForm(node))
    setBattleForm(emptyBattle())
    setBattleLoading(true)
    try {
      const battle = await adminApi.battle(node.id)
      setBattleForm(battleToForm(battle))
    } catch {
      // 该点位尚无战斗史料（或非战斗点位）时保持空表单
    } finally {
      setBattleLoading(false)
    }
  }

  const save = async () => {
    if (!nodeForm) return
    const nameZh = nodeForm.name_zh.trim()
    if (!nameZh) {
      setFormError(tt(lang, '点位中文名称不能为空', 'The Chinese node name is required'))
      return
    }
    const sort = Number(nodeForm.node_sort)
    const lng = Number(nodeForm.longitude)
    const lat = Number(nodeForm.latitude)
    if (!nodeForm.node_sort.trim() || !Number.isFinite(sort)) {
      setFormError(tt(lang, '排序必须为数字', 'Sort order must be a number'))
      return
    }
    if (!Number.isFinite(lng) || !Number.isFinite(lat)) {
      setFormError(tt(lang, '经纬度必须为数字', 'Longitude and latitude must be numbers'))
      return
    }
    if (lng < -180 || lng > 180 || lat < -90 || lat > 90) {
      setFormError(
        tt(lang, '经纬度超出有效范围（经度 ±180，纬度 ±90）', 'Coordinates out of range (lng ±180, lat ±90)'),
      )
      return
    }

    const body: Partial<AdminNode> = {
      node_type: nodeForm.node_type,
      node_sort: sort,
      longitude: lng,
      latitude: lat,
      icon_key: nodeForm.icon_key.trim() || null,
      enable: nodeForm.enable,
      name_zh: nameZh,
      name_en: nodeForm.name_en.trim() || null,
      brief_zh: nodeForm.brief_zh,
      brief_en: nodeForm.brief_en,
    }

    const battleBody: Partial<AdminBattle> = {
      enemy_troop_num: battleForm.enemy_troop_num,
      our_troop_num: battleForm.our_troop_num,
      enemy_equipment: battleForm.enemy_equipment,
      our_equipment: battleForm.our_equipment,
      battle_start_date: battleForm.battle_start_date || null,
      battle_end_date: battleForm.battle_end_date || null,
      enable: battleForm.enable,
      langs: {
        'zh-CN': {
          story_summary: battleForm.story_summary_zh,
          battle_process: battleForm.battle_process_zh,
          battle_significance: battleForm.battle_significance_zh,
        },
        'en-US': {
          story_summary: battleForm.story_summary_en,
          battle_process: battleForm.battle_process_en,
          battle_significance: battleForm.battle_significance_en,
        },
      },
    }

    setSaving(true)
    setFormError('')
    try {
      let nodeId = nodeForm.id
      if (nodeId === null) {
        const created = await adminApi.createNode(body)
        nodeId = created.id
      } else {
        await adminApi.updateNode(nodeId, body)
      }
      // 仅战斗类型点位维护战斗史料
      if (nodeForm.node_type === 2) await adminApi.saveBattle(nodeId, battleBody)
      setNodeForm(null)
      setNotice(
        nodeForm.id === null
          ? tt(lang, '点位已创建', 'Node created')
          : tt(lang, '点位与战斗史料已保存', 'Node and battle record saved'),
      )
      await load()
    } catch (e) {
      setFormError(errText(e, lang))
    } finally {
      setSaving(false)
    }
  }

  const toggleEnable = async (node: AdminNode) => {
    setError('')
    try {
      await adminApi.updateNode(node.id, { enable: node.enable === 1 ? 0 : 1 })
      setNotice(
        node.enable === 1 ? tt(lang, '点位已停用', 'Node disabled') : tt(lang, '点位已启用', 'Node enabled'),
      )
      await load()
    } catch (e) {
      setError(errText(e, lang))
    }
  }

  const doDelete = async () => {
    if (!pendingDelete) return
    setDeleting(true)
    try {
      await adminApi.deleteNode(pendingDelete.id)
      setNotice(tt(lang, '点位已删除', 'Node deleted'))
      setPendingDelete(null)
      await load()
    } catch (e) {
      setError(errText(e, lang))
      setPendingDelete(null)
    } finally {
      setDeleting(false)
    }
  }

  const isBattle = nodeForm?.node_type === 2

  return (
    <div>
      <h3 className="admin-page-title">{tt(lang, '战斗节点管理', 'Battle nodes')}</h3>
      <p className="admin-page-desc">
        {tt(
          lang,
          '维护长征路线点位（起点 / 战斗 / 终点）、中英双语名称与简介，以及战斗类型的全套史料。',
          'Manage route nodes (start / battle / end), bilingual names and briefs, plus the full battle record for battle nodes.',
        )}
      </p>

      {error && <TipBar kind="error" text={error} onClose={() => setError('')} />}
      {notice && <TipBar kind="ok" text={notice} onClose={() => setNotice('')} />}

      <div className="admin-toolbar">
        <input
          className="admin-input grow"
          type="text"
          value={keyword}
          placeholder={tt(lang, '搜索中文名 / 英文名 / 图标键', 'Search name (zh/en) or icon key')}
          onChange={(e) => setKeyword(e.target.value)}
        />
        <select className="admin-select" value={typeFilter} onChange={(e) => setTypeFilter(e.target.value)}>
          <option value="all">{tt(lang, '全部类型', 'All types')}</option>
          <option value="1">{nodeTypeLabel(1, lang)}</option>
          <option value="2">{nodeTypeLabel(2, lang)}</option>
          <option value="3">{nodeTypeLabel(3, lang)}</option>
        </select>
        <button className="admin-btn ghost" type="button" onClick={() => void load()} disabled={loading}>
          {tt(lang, '刷新', 'Refresh')}
        </button>
        <button className="admin-btn primary" type="button" onClick={openCreate}>
          + {tt(lang, '新建点位', 'New node')}
        </button>
      </div>

      {loading ? (
        <Loading lang={lang} />
      ) : filtered.length === 0 ? (
        <Empty lang={lang} text={tt(lang, '暂无点位数据', 'No nodes yet')} />
      ) : (
        <>
          <div className="admin-table-wrap">
            <table className="admin-table">
              <thead>
                <tr>
                  <th className="nowrap">ID</th>
                  <th className="nowrap">{tt(lang, '排序', 'Sort')}</th>
                  <th className="nowrap">{tt(lang, '类型', 'Type')}</th>
                  <th className="nowrap">{tt(lang, '经纬度', 'Coordinates')}</th>
                  <th>{tt(lang, '名称', 'Name')}</th>
                  <th className="nowrap">{tt(lang, '状态', 'Status')}</th>
                  <th className="nowrap">{tt(lang, '操作', 'Actions')}</th>
                </tr>
              </thead>
              <tbody>
                {filtered.map((n) => (
                  <tr key={n.id}>
                    <td className="nowrap">{n.id}</td>
                    <td className="nowrap">{n.node_sort}</td>
                    <td className="nowrap">{nodeTypeLabel(n.node_type, lang)}</td>
                    <td className="nowrap">
                      {Number(n.longitude).toFixed(3)}, {Number(n.latitude).toFixed(3)}
                    </td>
                    <td>
                      <span className="admin-cell-strong">{n.name_zh || '—'}</span>
                      <span className="admin-cell-sub">{n.name_en || '—'}</span>
                    </td>
                    <td className="nowrap">
                      <EnableBadge value={n.enable} lang={lang} />
                    </td>
                    <td className="nowrap">
                      <div className="admin-btn-row">
                        <button className="admin-btn sm" type="button" onClick={() => void openEdit(n)}>
                          {tt(lang, '编辑', 'Edit')}
                        </button>
                        <button className="admin-btn sm ghost" type="button" onClick={() => void toggleEnable(n)}>
                          {n.enable === 1 ? tt(lang, '停用', 'Disable') : tt(lang, '启用', 'Enable')}
                        </button>
                        <button className="admin-btn sm danger" type="button" onClick={() => setPendingDelete(n)}>
                          {tt(lang, '删除', 'Delete')}
                        </button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <p className="admin-hint">
            {tt(
              lang,
              `共显示 ${filtered.length} / ${nodes.length} 个点位（该接口返回全量数据，采用前端筛选）。`,
              `Showing ${filtered.length} / ${nodes.length} nodes (the API returns the full list, filtered on the client).`,
            )}
          </p>
        </>
      )}

      {nodeForm && (
        <Modal
          title={
            nodeForm.id === null
              ? tt(lang, '新建点位', 'New node')
              : `${tt(lang, '编辑点位', 'Edit node')} #${nodeForm.id}`
          }
          onClose={() => setNodeForm(null)}
          size="wide"
          footer={
            <>
              <button className="admin-btn ghost" type="button" onClick={() => setNodeForm(null)} disabled={saving}>
                {tt(lang, '取消', 'Cancel')}
              </button>
              <button className="admin-btn primary" type="button" onClick={() => void save()} disabled={saving}>
                {saving ? tt(lang, '保存中…', 'Saving…') : tt(lang, '保存', 'Save')}
              </button>
            </>
          }
        >
          {formError && <TipBar kind="error" text={formError} onClose={() => setFormError('')} />}

          <Collapse title={tt(lang, '基础信息', 'Basic info')} defaultOpen>
            <div className="admin-form">
              <div className="admin-form-grid">
                <FormRow label={tt(lang, '点位类型', 'Node type')}>
                  <select
                    className="admin-select"
                    value={nodeForm.node_type}
                    onChange={(e) => setNodeForm({ ...nodeForm, node_type: Number(e.target.value) })}
                  >
                    <option value={1}>{nodeTypeLabel(1, lang)}</option>
                    <option value={2}>{nodeTypeLabel(2, lang)}</option>
                    <option value={3}>{nodeTypeLabel(3, lang)}</option>
                  </select>
                </FormRow>
                <FormRow label={tt(lang, '路线排序', 'Sort order')}>
                  <input
                    type="number"
                    value={nodeForm.node_sort}
                    onChange={(e) => setNodeForm({ ...nodeForm, node_sort: e.target.value })}
                  />
                </FormRow>
                <FormRow label={tt(lang, '经度', 'Longitude')}>
                  <input
                    type="number"
                    step="0.0001"
                    value={nodeForm.longitude}
                    onChange={(e) => setNodeForm({ ...nodeForm, longitude: e.target.value })}
                  />
                </FormRow>
                <FormRow label={tt(lang, '纬度', 'Latitude')}>
                  <input
                    type="number"
                    step="0.0001"
                    value={nodeForm.latitude}
                    onChange={(e) => setNodeForm({ ...nodeForm, latitude: e.target.value })}
                  />
                </FormRow>
                <FormRow label={tt(lang, '图标键', 'Icon key')}>
                  <input
                    type="text"
                    value={nodeForm.icon_key}
                    placeholder="start / battle / end"
                    onChange={(e) => setNodeForm({ ...nodeForm, icon_key: e.target.value })}
                  />
                </FormRow>
                <FormRow label={tt(lang, '启用', 'Enabled')}>
                  <label className="admin-check">
                    <input
                      type="checkbox"
                      checked={nodeForm.enable === 1}
                      onChange={(e) => setNodeForm({ ...nodeForm, enable: e.target.checked ? 1 : 0 })}
                    />
                    {tt(lang, '对外展示该点位', 'Show this node publicly')}
                  </label>
                </FormRow>
              </div>

              <FormRow label={tt(lang, '中文名称', 'Name (zh)')}>
                <input
                  type="text"
                  value={nodeForm.name_zh}
                  onChange={(e) => setNodeForm({ ...nodeForm, name_zh: e.target.value })}
                />
              </FormRow>
              <FormRow label={tt(lang, '英文名称', 'Name (en)')}>
                <input
                  type="text"
                  value={nodeForm.name_en}
                  onChange={(e) => setNodeForm({ ...nodeForm, name_en: e.target.value })}
                />
              </FormRow>
              <FormRow label={tt(lang, '中文简介', 'Brief (zh)')}>
                <textarea
                  value={nodeForm.brief_zh}
                  onChange={(e) => setNodeForm({ ...nodeForm, brief_zh: e.target.value })}
                />
              </FormRow>
              <FormRow label={tt(lang, '英文简介', 'Brief (en)')}>
                <textarea
                  value={nodeForm.brief_en}
                  onChange={(e) => setNodeForm({ ...nodeForm, brief_en: e.target.value })}
                />
              </FormRow>
            </div>
          </Collapse>

          {isBattle ? (
            battleLoading ? (
              <Loading lang={lang} text={tt(lang, '正在读取战斗史料…', 'Loading battle record…')} />
            ) : (
              <>
                <Collapse title={tt(lang, '战斗基础数据', 'Battle data')} defaultOpen>
                  <div className="admin-form">
                    <div className="admin-form-grid">
                      <FormRow label={tt(lang, '我方兵力', 'Our troops')}>
                        <input
                          type="text"
                          value={battleForm.our_troop_num}
                          onChange={(e) => setBattleForm({ ...battleForm, our_troop_num: e.target.value })}
                        />
                      </FormRow>
                      <FormRow label={tt(lang, '敌方兵力', 'Enemy troops')}>
                        <input
                          type="text"
                          value={battleForm.enemy_troop_num}
                          onChange={(e) => setBattleForm({ ...battleForm, enemy_troop_num: e.target.value })}
                        />
                      </FormRow>
                      <FormRow label={tt(lang, '开始日期', 'Start date')}>
                        <input
                          type="date"
                          value={battleForm.battle_start_date}
                          onChange={(e) => setBattleForm({ ...battleForm, battle_start_date: e.target.value })}
                        />
                      </FormRow>
                      <FormRow label={tt(lang, '结束日期', 'End date')}>
                        <input
                          type="date"
                          value={battleForm.battle_end_date}
                          onChange={(e) => setBattleForm({ ...battleForm, battle_end_date: e.target.value })}
                        />
                      </FormRow>
                    </div>
                    <FormRow label={tt(lang, '我方装备', 'Our equipment')}>
                      <textarea
                        value={battleForm.our_equipment}
                        onChange={(e) => setBattleForm({ ...battleForm, our_equipment: e.target.value })}
                      />
                    </FormRow>
                    <FormRow label={tt(lang, '敌方装备', 'Enemy equipment')}>
                      <textarea
                        value={battleForm.enemy_equipment}
                        onChange={(e) => setBattleForm({ ...battleForm, enemy_equipment: e.target.value })}
                      />
                    </FormRow>
                    <FormRow label={tt(lang, '战斗详情启用', 'Battle enabled')}>
                      <label className="admin-check">
                        <input
                          type="checkbox"
                          checked={battleForm.enable === 1}
                          onChange={(e) => setBattleForm({ ...battleForm, enable: e.target.checked ? 1 : 0 })}
                        />
                        {tt(lang, '对外展示战斗史料', 'Show the battle record publicly')}
                      </label>
                    </FormRow>
                  </div>
                </Collapse>

                <Collapse title={tt(lang, '中文史料：梗概 / 过程 / 意义', 'Chinese texts: summary / process / significance')}>
                  <div className="admin-form">
                    <FormRow label={tt(lang, '战斗梗概', 'Summary')}>
                      <textarea
                        value={battleForm.story_summary_zh}
                        onChange={(e) => setBattleForm({ ...battleForm, story_summary_zh: e.target.value })}
                      />
                    </FormRow>
                    <FormRow label={tt(lang, '战斗过程', 'Process')}>
                      <textarea
                        value={battleForm.battle_process_zh}
                        onChange={(e) => setBattleForm({ ...battleForm, battle_process_zh: e.target.value })}
                      />
                    </FormRow>
                    <FormRow label={tt(lang, '历史意义', 'Significance')}>
                      <textarea
                        value={battleForm.battle_significance_zh}
                        onChange={(e) => setBattleForm({ ...battleForm, battle_significance_zh: e.target.value })}
                      />
                    </FormRow>
                  </div>
                </Collapse>

                <Collapse title={tt(lang, 'English texts: summary / process / significance', 'English texts: summary / process / significance')}>
                  <div className="admin-form">
                    <FormRow label={tt(lang, '梗概 (EN)', 'Summary')}>
                      <textarea
                        value={battleForm.story_summary_en}
                        onChange={(e) => setBattleForm({ ...battleForm, story_summary_en: e.target.value })}
                      />
                    </FormRow>
                    <FormRow label={tt(lang, '过程 (EN)', 'Process')}>
                      <textarea
                        value={battleForm.battle_process_en}
                        onChange={(e) => setBattleForm({ ...battleForm, battle_process_en: e.target.value })}
                      />
                    </FormRow>
                    <FormRow label={tt(lang, '意义 (EN)', 'Significance')}>
                      <textarea
                        value={battleForm.battle_significance_en}
                        onChange={(e) => setBattleForm({ ...battleForm, battle_significance_en: e.target.value })}
                      />
                    </FormRow>
                  </div>
                </Collapse>
              </>
            )
          ) : (
            <div className="admin-tip info">
              <span>
                {tt(
                  lang,
                  '当前点位类型不是「战斗」，保存时不会写入战斗史料。',
                  'This node is not a battle node, so no battle record will be written.',
                )}
              </span>
            </div>
          )}
        </Modal>
      )}

      {pendingDelete && (
        <Confirm
          lang={lang}
          busy={deleting}
          text={tt(
            lang,
            `确认删除点位「${pendingDelete.name_zh || pendingDelete.id}」？删除后前台不再展示。`,
            `Delete node "${pendingDelete.name_en || pendingDelete.name_zh || pendingDelete.id}"? It will no longer be shown on the site.`,
          )}
          onOk={() => void doDelete()}
          onCancel={() => setPendingDelete(null)}
        />
      )}
    </div>
  )
}
