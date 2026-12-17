"""Enhanced Analytics models for funnels, retention, and cohort analysis."""

from sqlalchemy import Column, String, Integer, Boolean, DateTime, ForeignKey, Text, JSON, Float, Date
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func

from app.database import Base


class AnalyticsFunnel(Base):
    """Defines a conversion funnel for tracking user progression through steps."""
    __tablename__ = "analytics_funnels"

    id = Column(String(36), primary_key=True)
    organization_id = Column(String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)

    # Funnel identification
    funnel_key = Column(String(100), nullable=False)  # unique key
    funnel_name = Column(String(255), nullable=False)
    funnel_description = Column(Text, nullable=True)

    # Funnel configuration
    funnel_type = Column(String(50), nullable=False)  # user_journey, conversion, activation, retention
    steps = Column(JSON, nullable=False)  # array of step definitions with conditions

    # Status
    is_active = Column(Boolean, default=True)
    is_system = Column(Boolean, default=False)

    # Metadata
    created_by = Column(String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)

    # Relationships
    results = relationship("AnalyticsFunnelResult", back_populates="funnel", cascade="all, delete-orphan")


class AnalyticsFunnelStep(Base):
    """Individual step in a funnel."""
    __tablename__ = "analytics_funnel_steps"

    id = Column(String(36), primary_key=True)
    funnel_id = Column(String(36), ForeignKey("analytics_funnels.id", ondelete="CASCADE"), nullable=False, index=True)

    # Step configuration
    step_order = Column(Integer, nullable=False)
    step_name = Column(String(255), nullable=False)
    step_key = Column(String(100), nullable=False)  # unique within funnel

    # Step conditions (event types, page views, actions, etc.)
    conditions = Column(JSON, nullable=False)  # array of condition objects

    # Step metadata
    description = Column(Text, nullable=True)

    # Relationships
    funnel = relationship("AnalyticsFunnel", back_populates="steps")


class AnalyticsFunnelResult(Base):
    """Stores funnel analysis results."""
    __tablename__ = "analytics_funnel_results"

    id = Column(String(36), primary_key=True)
    funnel_id = Column(String(36), ForeignKey("analytics_funnels.id", ondelete="CASCADE"), nullable=False, index=True)
    organization_id = Column(String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)

    # Analysis period
    period_start = Column(DateTime(timezone=True), nullable=False)
    period_end = Column(DateTime(timezone=True), nullable=False)

    # Results (JSON to store step-by-step metrics)
    step_metrics = Column(JSON, nullable=False)  # array of {step_id, users, conversion_rate, drop_off_rate}

    # Summary metrics
    total_users_entered = Column(Integer, nullable=False)
    total_users_completed = Column(Integer, nullable=False)
    overall_conversion_rate = Column(Float, nullable=False)

    # Metadata
    calculated_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    # Relationships
    funnel = relationship("AnalyticsFunnel", back_populates="results")


class AnalyticsCohort(Base):
    """Defines a cohort for retention analysis."""
    __tablename__ = "analytics_cohorts"

    id = Column(String(36), primary_key=True)
    organization_id = Column(String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)

    # Cohort identification
    cohort_key = Column(String(100), nullable=False)
    cohort_name = Column(String(255), nullable=False)
    cohort_description = Column(Text, nullable=True)

    # Cohort definition (who belongs to this cohort)
    cohort_criteria = Column(JSON, nullable=False)  # conditions for cohort membership
    cohort_type = Column(String(50), nullable=False)  # user_signup, first_purchase, feature_adoption, etc.

    # Status
    is_active = Column(Boolean, default=True)
    is_system = Column(Boolean, default=False)

    # Metadata
    created_by = Column(String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)

    # Relationships
    retention_data = relationship("AnalyticsCohortRetention", back_populates="cohort", cascade="all, delete-orphan")


class AnalyticsCohortRetention(Base):
    """Stores retention metrics for cohorts over time."""
    __tablename__ = "analytics_cohort_retention"

    id = Column(String(36), primary_key=True)
    cohort_id = Column(String(36), ForeignKey("analytics_cohorts.id", ondelete="CASCADE"), nullable=False, index=True)
    organization_id = Column(String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)

    # Time period
    period_start = Column(DateTime(timezone=True), nullable=False)
    period_end = Column(DateTime(timezone=True), nullable=False)

    # Retention metrics (JSON to store day/week/month retention)
    retention_metrics = Column(JSON, nullable=False)  # array of {period, retained_users, retention_rate}

    # Summary metrics
    initial_cohort_size = Column(Integer, nullable=False)
    avg_retention_rate = Column(Float, nullable=False)

    # Metadata
    calculated_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    # Relationships
    cohort = relationship("AnalyticsCohort", back_populates="retention_data")


class AnalyticsExperiment(Base):
    """Defines A/B tests and experiments."""
    __tablename__ = "analytics_experiments"

    id = Column(String(36), primary_key=True)
    organization_id = Column(String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)

    # Experiment identification
    experiment_key = Column(String(100), nullable=False)
    experiment_name = Column(String(255), nullable=False)
    experiment_description = Column(Text, nullable=True)

    # Experiment configuration
    experiment_type = Column(String(50), nullable=False)  # ab_test, multivariate, feature_flag
    variants = Column(JSON, nullable=False)  # array of variant definitions
    traffic_allocation = Column(JSON, nullable=True)  # percentage allocation per variant

    # Targeting
    target_criteria = Column(JSON, nullable=True)  # conditions for who sees the experiment

    # Status
    status = Column(String(50), nullable=False, default="draft")  # draft, running, paused, completed
    start_date = Column(DateTime(timezone=True), nullable=True)
    end_date = Column(DateTime(timezone=True), nullable=True)

    # Success metrics
    success_metrics = Column(JSON, nullable=True)  # array of metric definitions

    # Metadata
    created_by = Column(String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)

    # Relationships
    results = relationship("AnalyticsExperimentResult", back_populates="experiment", cascade="all, delete-orphan")


class AnalyticsExperimentResult(Base):
    """Stores experiment results and statistical analysis."""
    __tablename__ = "analytics_experiment_results"

    id = Column(String(36), primary_key=True)
    experiment_id = Column(String(36), ForeignKey("analytics_experiments.id", ondelete="CASCADE"), nullable=False, index=True)
    organization_id = Column(String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)

    # Analysis period
    period_start = Column(DateTime(timezone=True), nullable=False)
    period_end = Column(DateTime(timezone=True), nullable=False)

    # Results per variant (JSON to store variant metrics)
    variant_metrics = Column(JSON, nullable=False)  # array of {variant_id, users, conversions, conversion_rate, statistical_significance}

    # Overall results
    winner_variant_id = Column(String(100), nullable=True)
    confidence_level = Column(Float, nullable=True)
    is_significant = Column(Boolean, nullable=True)

    # Metadata
    calculated_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    # Relationships
    experiment = relationship("AnalyticsExperiment", back_populates="results")


class AnalyticsCustomReport(Base):
    """User-defined custom reports."""
    __tablename__ = "analytics_enhanced_reports"

    id = Column(String(36), primary_key=True)
    organization_id = Column(String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)

    # Report identification
    report_key = Column(String(100), nullable=False)
    report_name = Column(String(255), nullable=False)
    report_description = Column(Text, nullable=True)

    # Report configuration
    report_type = Column(String(50), nullable=False)  # funnel, cohort, experiment, custom_query
    configuration = Column(JSON, nullable=False)  # report-specific configuration

    # Scheduling
    is_scheduled = Column(Boolean, default=False)
    schedule_cron = Column(String(100), nullable=True)  # cron expression for scheduling
    last_run_at = Column(DateTime(timezone=True), nullable=True)
    next_run_at = Column(DateTime(timezone=True), nullable=True)

    # Status
    is_active = Column(Boolean, default=True)
    is_public = Column(Boolean, default=False)  # can be shared with other users

    # Metadata
    created_by = Column(String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)


class AnalyticsReportResult(Base):
    """Stores results of custom reports."""
    __tablename__ = "analytics_enhanced_report_results"

    id = Column(String(36), primary_key=True)
    report_id = Column(String(36), ForeignKey("analytics_enhanced_reports.id", ondelete="CASCADE"), nullable=False, index=True)
    organization_id = Column(String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)

    # Result data
    result_data = Column(JSON, nullable=False)  # report output data
    result_metadata = Column(JSON, nullable=True)  # execution metadata, timing, etc.

    # Execution info
    executed_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    execution_time_ms = Column(Integer, nullable=True)
    status = Column(String(50), nullable=False, default="success")  # success, failed, timeout
    error_message = Column(Text, nullable=True)

    # Relationships
    report = relationship("AnalyticsCustomReport")
