import {
  Button,
  Card,
  Col,
  Form,
  Input,
  InputNumber,
  List,
  Modal,
  Row,
  Select,
  Space,
  Tabs,
  Tag,
  message,
} from 'antd';
import { useCallback, useEffect, useState } from 'react';

import { adminGet, adminPost, adminPut } from '../services/http';

interface SchemaResult {
  version: number;
  definition: ({ layouts?: { mode: string; layout: string }[] } & Record<string, unknown>) | null;
}

interface ThemeRow {
  id?: string;
  name: string;
  version?: number;
}

interface ComponentRow {
  id?: string;
  key: string;
  level: number;
  name: string;
  path: string;
  panels?: string[];
  enabled?: boolean;
}

interface ThemeFormValues {
  name: string;
  tokens: string;
}

interface ComponentFormValues {
  key: string;
  level: number;
  name: string;
  path: string;
  panels: string[];
}

const PANEL_OPTIONS = ['header', 'body', 'footer'].map((value) => ({ value, label: value }));

function errorMessage(error: unknown): string {
  return error instanceof Error ? error.message : '操作失败，请重试';
}

function parseJsonObject(text: string, label: string): Record<string, unknown> {
  let parsed: unknown;
  try {
    parsed = JSON.parse(text);
  } catch {
    throw new Error(`${label} 不是合法 JSON`);
  }
  if (typeof parsed !== 'object' || parsed === null || Array.isArray(parsed)) {
    throw new Error(`${label} 必须是 JSON 对象`);
  }
  return parsed as Record<string, unknown>;
}

export default function UiPage() {
  const [schema, setSchema] = useState<SchemaResult | null>(null);
  const [themes, setThemes] = useState<ThemeRow[]>([]);
  const [components, setComponents] = useState<ComponentRow[]>([]);

  const [schemaOpen, setSchemaOpen] = useState(false);
  const [schemaDraft, setSchemaDraft] = useState('');
  const [schemaBusy, setSchemaBusy] = useState(false);

  const [themeOpen, setThemeOpen] = useState(false);
  const [editingTheme, setEditingTheme] = useState<ThemeRow | null>(null);
  const [themeBusy, setThemeBusy] = useState(false);
  const [themeForm] = Form.useForm<ThemeFormValues>();

  const [componentOpen, setComponentOpen] = useState(false);
  const [editingComponent, setEditingComponent] = useState<ComponentRow | null>(null);
  const [componentBusy, setComponentBusy] = useState(false);
  const [componentForm] = Form.useForm<ComponentFormValues>();

  const load = useCallback(async () => {
    const [nextSchema, nextThemes, nextComponents] = await Promise.all([
      adminGet<SchemaResult>('/ui/schema'),
      adminGet<ThemeRow[]>('/ui/themes'),
      adminGet<ComponentRow[]>('/ui/components'),
    ]);
    setSchema(nextSchema);
    setThemes(nextThemes);
    setComponents(nextComponents);
  }, []);

  useEffect(() => {
    void load().catch((error: unknown) => {
      void message.error(errorMessage(error));
    });
  }, [load]);

  useEffect(() => {
    if (!themeOpen) {
      return;
    }
    if (editingTheme) {
      themeForm.setFieldsValue({ name: editingTheme.name, tokens: '' });
    } else {
      themeForm.resetFields();
    }
  }, [editingTheme, themeForm, themeOpen]);

  useEffect(() => {
    if (!componentOpen) {
      return;
    }
    if (editingComponent) {
      componentForm.setFieldsValue({
        key: editingComponent.key,
        level: editingComponent.level,
        name: editingComponent.name,
        path: editingComponent.path,
        panels: editingComponent.panels ?? [],
      });
    } else {
      componentForm.resetFields();
      componentForm.setFieldsValue({ level: 1, panels: [] });
    }
  }, [componentForm, componentOpen, editingComponent]);

  function openSchemaEditor() {
    setSchemaDraft(JSON.stringify(schema?.definition ?? {}, null, 2));
    setSchemaOpen(true);
  }

  async function validateSchema() {
    setSchemaBusy(true);
    try {
      const definition = parseJsonObject(schemaDraft, 'Schema');
      const result = await adminPost<{ valid: boolean; errors: string[] }>(
        '/ui/schema/validate',
        definition,
      );
      if (result.valid) {
        void message.success('Schema 校验通过');
      } else {
        void message.error(result.errors.join('；') || 'Schema 校验未通过');
      }
    } catch (error) {
      void message.error(errorMessage(error));
    } finally {
      setSchemaBusy(false);
    }
  }

  async function publishSchema() {
    setSchemaBusy(true);
    try {
      const definition = parseJsonObject(schemaDraft, 'Schema');
      await adminPut('/ui/schema', { definition });
      void message.success('Schema 已发布');
      setSchemaOpen(false);
      await load();
    } catch (error) {
      void message.error(errorMessage(error));
    } finally {
      setSchemaBusy(false);
    }
  }

  function openThemeCreate() {
    setEditingTheme(null);
    setThemeOpen(true);
  }

  function openThemeEdit(theme: ThemeRow) {
    setEditingTheme(theme);
    setThemeOpen(true);
  }

  async function submitTheme(values: ThemeFormValues) {
    setThemeBusy(true);
    try {
      const tokens = parseJsonObject(values.tokens, '主题 tokens');
      await adminPost('/ui/themes', { name: values.name.trim(), tokens });
      void message.success(editingTheme ? '主题已更新' : '主题已创建');
      setThemeOpen(false);
      await load();
    } catch (error) {
      void message.error(errorMessage(error));
    } finally {
      setThemeBusy(false);
    }
  }

  function openComponentCreate() {
    setEditingComponent(null);
    setComponentOpen(true);
  }

  function openComponentEdit(component: ComponentRow) {
    setEditingComponent(component);
    setComponentOpen(true);
  }

  async function submitComponent(values: ComponentFormValues) {
    setComponentBusy(true);
    try {
      await adminPost('/ui/components', {
        key: values.key.trim(),
        level: values.level,
        name: values.name.trim(),
        path: values.path.trim(),
        panels: values.panels,
      });
      void message.success(editingComponent ? '组件已更新' : '组件已注册');
      setComponentOpen(false);
      await load();
    } catch (error) {
      void message.error(errorMessage(error));
    } finally {
      setComponentBusy(false);
    }
  }

  const combos = schema?.definition?.layouts ?? [];
  return (
    <div>
      <h2>界面设计器</h2>
      <Space style={{ marginBottom: 16 }}>
        <Button onClick={openSchemaEditor}>编辑 Schema</Button>
        <Button onClick={openThemeCreate}>新增主题</Button>
        <Button type="primary" onClick={openComponentCreate}>
          新增组件
        </Button>
      </Space>
      <Tabs
        items={(['normal', 'focus'] as const).map((mode) => ({
          key: mode,
          label: mode === 'normal' ? '普通模式' : '专注模式',
          children: (
            <Row gutter={16}>
              {(['single', 'dual'] as const).map((layout) => (
                <Col span={12} key={layout}>
                  <Card title={`${mode} / ${layout}`}>
                    {combos.some((item) => item.mode === mode && item.layout === layout) ? (
                      <Tag color="green">已配置</Tag>
                    ) : (
                      <Tag>待配置</Tag>
                    )}
                  </Card>
                </Col>
              ))}
            </Row>
          ),
        }))}
      />
      <Row gutter={16}>
        <Col span={12}>
          <Card title={`主题（${themes.length}）`}>
            <List
              dataSource={themes}
              renderItem={(item) => (
                <List.Item
                  actions={[
                    <Button key="edit" type="link" onClick={() => openThemeEdit(item)}>
                      编辑
                    </Button>,
                  ]}
                >
                  {item.name}
                  {item.version ? ` · v${item.version}` : ''}
                </List.Item>
              )}
            />
          </Card>
        </Col>
        <Col span={12}>
          <Card title="组件注册（key / level）">
            <List
              dataSource={components}
              renderItem={(item) => (
                <List.Item
                  actions={[
                    <Button key="edit" type="link" onClick={() => openComponentEdit(item)}>
                      编辑
                    </Button>,
                  ]}
                >
                  {`${item.key} / L${item.level} · ${item.name}`}
                </List.Item>
              )}
            />
          </Card>
        </Col>
      </Row>

      <Modal
        open={schemaOpen}
        title={`编辑 Schema（当前 v${schema?.version ?? 0}）`}
        width={760}
        onCancel={() => setSchemaOpen(false)}
        footer={[
          <Button key="cancel" onClick={() => setSchemaOpen(false)}>
            取消
          </Button>,
          <Button key="validate" loading={schemaBusy} onClick={() => void validateSchema()}>
            校验
          </Button>,
          <Button key="publish" type="primary" loading={schemaBusy} onClick={() => void publishSchema()}>
            发布
          </Button>,
        ]}
      >
        <p>直接编辑 JSON。发布前可先校验；发布会生成新版本并下发。</p>
        <Input.TextArea
          value={schemaDraft}
          onChange={(event) => setSchemaDraft(event.target.value)}
          rows={18}
          style={{ fontFamily: 'monospace' }}
        />
      </Modal>

      <Modal
        open={themeOpen}
        title={editingTheme ? `编辑主题：${editingTheme.name}` : '新增主题'}
        okText="保存"
        cancelText="取消"
        confirmLoading={themeBusy}
        onCancel={() => setThemeOpen(false)}
        onOk={() => themeForm.submit()}
      >
        <Form form={themeForm} layout="vertical" onFinish={(values) => void submitTheme(values)}>
          <Form.Item
            name="name"
            label="主题名"
            rules={[{ required: true, message: '请输入主题名' }]}
          >
            <Input maxLength={64} disabled={Boolean(editingTheme)} placeholder="例如：night" />
          </Form.Item>
          <Form.Item
            name="tokens"
            label="Tokens（JSON 对象）"
            extra="列表接口不返回 tokens；编辑同名主题时需粘贴完整 tokens，保存会覆盖并升级版本。"
            rules={[{ required: true, message: '请输入 tokens' }]}
          >
            <Input.TextArea
              rows={12}
              style={{ fontFamily: 'monospace' }}
              placeholder={'{\n  "colors": { "primary": "#3478E5" }\n}'}
            />
          </Form.Item>
        </Form>
      </Modal>

      <Modal
        open={componentOpen}
        title={editingComponent ? '编辑组件' : '新增组件'}
        okText="保存"
        cancelText="取消"
        confirmLoading={componentBusy}
        onCancel={() => setComponentOpen(false)}
        onOk={() => componentForm.submit()}
      >
        <Form
          form={componentForm}
          layout="vertical"
          initialValues={{ level: 1, panels: [] }}
          onFinish={(values) => void submitComponent(values)}
        >
          <Form.Item name="key" label="组件 key" rules={[{ required: true, message: '请输入 key' }]}>
            <Input maxLength={64} disabled={Boolean(editingComponent)} placeholder="例如：pet" />
          </Form.Item>
          <Form.Item name="level" label="等级" rules={[{ required: true, message: '请输入等级' }]}>
            <InputNumber min={1} style={{ width: '100%' }} disabled={Boolean(editingComponent)} />
          </Form.Item>
          <Form.Item name="name" label="显示名" rules={[{ required: true, message: '请输入显示名' }]}>
            <Input maxLength={64} placeholder="例如：宠物" />
          </Form.Item>
          <Form.Item name="path" label="组件路径" rules={[{ required: true, message: '请输入路径' }]}>
            <Input maxLength={128} placeholder="例如：pet-level-1" />
          </Form.Item>
          <Form.Item name="panels" label="允许面板">
            <Select mode="multiple" options={PANEL_OPTIONS} placeholder="选择 header / body / footer" />
          </Form.Item>
        </Form>
      </Modal>
    </div>
  );
}
